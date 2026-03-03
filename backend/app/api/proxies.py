"""代理 IP 池管理 - 数据库持久化 + Excel/CSV 导入。

GOST 相关接口与路径、Schema 参考 gost_proxy/agent/gost_client.py，与 Swagger 一致：
- GET/POST /config/chains, DELETE/GET/PUT /config/chains/{chain}
- GET/POST /config/hops, DELETE/GET/PUT /config/hops/{hop}
- NodeConfig: name, addr, connector{type, auth{username, password}}, dialer{type}
- HopConfig: name, selector?, nodes (NodeConfig[])

Swagger: https://api.gost.run/swagger-ui/?url=/docs/swagger.yaml#/Hop/createHopRequest
"""
import csv
import io
import logging
import os
from datetime import datetime

import httpx
import yaml
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.api.gost import get_gost_client
from app.config import settings
from app.database import async_session
from app.crud import (
    get_proxy_nodes,
    save_proxy_nodes,
    get_proxy_node,
    create_proxy_node,
    update_proxy_node,
    delete_proxy_node,
    batch_update_proxy_status,
)
from app.database import ProxyNode

router = APIRouter(dependencies=[Depends(get_current_user)])
logger = logging.getLogger(__name__)


def _filter_syncable(nodes: list[ProxyNode]) -> list[ProxyNode]:
    """仅保留可同步的代理：未到期且状态为启用（active）。"""
    now = datetime.now()
    result = []
    for n in nodes:
        status = getattr(n, "status", None) or "active"
        if status != "active":
            logger.debug("跳过暂停代理: id=%s addr=%s:%s", n.id, n.host, n.port)
            continue
        exp = getattr(n, "expires_at", None)
        if exp is not None and exp <= now:
            logger.debug("跳过已到期代理: id=%s addr=%s:%s expires_at=%s", n.id, n.host, n.port, exp)
            continue
        result.append(n)
    excluded = len(nodes) - len(result)
    if excluded:
        logger.info("同步时排除 %s 个代理（已到期或已暂停），实际同步 %s 个", excluded, len(result))
    return result


def _format_gost_error(e: httpx.HTTPError) -> str:
    """将 GOST API 调用异常格式化为详细错误信息。"""
    parts = [str(e)]
    if isinstance(e, httpx.HTTPStatusError):
        r = e.response
        parts.append(f"状态码: {r.status_code}")
        try:
            body = r.text
            if body:
                parts.append(f"响应: {body[:500]}" if len(body) > 500 else f"响应: {body}")
        except Exception:
            pass
        if r.request:
            parts.append(f"请求: {r.request.method} {r.request.url}")
    elif getattr(e, "request", None):
        parts.append(f"请求: {e.request.method} {e.request.url}")
    return " | ".join(parts)


COL_ALIASES = {
    "地址": "host", "host": "host", "ip": "host", "IP": "host", "服务器": "host",
    "端口": "port", "port": "port",
    "协议": "protocol", "protocol": "protocol", "类型": "protocol",
    "账号": "username", "username": "username", "用户": "username", "用户名": "username",
    "密码": "password", "password": "password", "passwd": "password",
}


class ProxyItem(BaseModel):
    host: str
    port: int
    protocol: str = "http"
    username: str = ""
    password: str = ""


def _get(row: list, i: int):
    try:
        return row[i] if i < len(row) else None
    except (IndexError, TypeError):
        return None


def _parse_rows(header: list[str], rows: list[list]) -> list[ProxyItem]:
    col_map = {}
    for i, h in enumerate(header):
        key = COL_ALIASES.get(h, h.lower() if h else "")
        if key:
            col_map[key] = i
    if "host" not in col_map or "port" not in col_map:
        raise HTTPException(status_code=400, detail="需包含「地址」和「端口」列")
    result = []
    for row in rows:
        if not row:
            continue
        host = _get(row, col_map["host"])
        port = _get(row, col_map["port"])
        if not host or not port:
            continue
        try:
            port = int(port) if isinstance(port, (int, float)) else int(str(port).strip())
        except (ValueError, TypeError):
            continue
        protocol = "http"
        if "protocol" in col_map:
            p = _get(row, col_map["protocol"])
            if p:
                p = str(p).strip().lower()
                if p in ("http", "https", "socks5"):
                    protocol = p
        username = str(_get(row, col_map["username"]) or "").strip() if "username" in col_map else ""
        password = str(_get(row, col_map["password"]) or "").strip() if "password" in col_map else ""
        result.append(ProxyItem(host=str(host).strip(), port=port, protocol=protocol, username=username, password=password))
    return result


def parse_excel(content: bytes) -> list[ProxyItem]:
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    rows = list(wb.active.iter_rows(values_only=True))
    if not rows:
        return []
    header = [str(c).strip() if c else "" for c in rows[0]]
    return _parse_rows(header, rows[1:])


def parse_csv(content: bytes) -> list[ProxyItem]:
    text = content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    return _parse_rows([str(c).strip() for c in rows[0]], rows[1:])


def _to_gost_node(item: ProxyItem, index: int) -> dict:
    """构造 NodeConfig，与 gost_client 一致：name, addr, connector{type, auth}, dialer{type}。"""
    conn_type = "socks5" if item.protocol == "socks5" else item.protocol if item.protocol in ("http", "https") else "http"
    connector: dict = {"type": conn_type}
    if item.username or item.password:
        connector["auth"] = {"username": item.username or "", "password": item.password or ""}
    return {
        "name": f"proxy-{index + 1}",
        "addr": f"{item.host}:{item.port}",
        "connector": connector,
        "dialer": {"type": "tcp"},
    }


async def _sync_to_gost(nodes: list[dict]) -> None:
    """通过更新 chain 同步 hop-0（路径与 gost_client 一致：/config/chains, /config/reload, POST /config 保存）。"""
    hop_data = {
        "name": "hop-0",
        "selector": {"strategy": "hash", "maxFails": 3, "failTimeout": "60s"},
        "nodes": nodes,
    }
    client = get_gost_client()
    async with client:
        r = await client.get("/config/chains/chain-0")
        if r.status_code == 404:
            chain_data = {"name": "chain-0", "hops": [hop_data]}
            r_create = await client.post("/config/chains", json=chain_data)
            r_create.raise_for_status()
        else:
            r.raise_for_status()
            raw = r.json()
            # GOST API 可能返回 {data: chain} 或直接 chain；data 可能为 null（chain 实际不存在）
            chain = (raw.get("data", raw) if isinstance(raw, dict) else raw) or {}
            if not chain or chain.get("name") != "chain-0":
                # GET 返回 200 但 chain 为空或非 chain-0，说明 chain-0 不存在，改为 POST 创建
                chain_data = {"name": "chain-0", "hops": [hop_data]}
                r_create = await client.post("/config/chains", json=chain_data)
                r_create.raise_for_status()
            else:
                hops = list(chain.get("hops") or [])
                found = False
                for h in hops:
                    if h.get("name") == "hop-0":
                        h.update(hop_data)
                        found = True
                        break
                if not found:
                    hops.append(hop_data)
                put_body = {"name": "chain-0", "hops": hops}
                r_put = await client.put("/config/chains/chain-0", json=put_body)
                if not r_put.is_success:
                    logger.warning("PUT chain 失败: status=%s body=%s", r_put.status_code, r_put.text[:500])
                r_put.raise_for_status()
        # 通过 GET /config 取回完整配置（含 chains/hops），再写 YAML 到文件，避免 POST /config 不导出动态配置
        r_cfg = await client.get("/config", params={"format": "json"})
        r_cfg.raise_for_status()
        raw = r_cfg.json()
        full_config = raw.get("data", raw) if isinstance(raw, dict) and "data" in raw else raw
        if not isinstance(full_config, dict):
            full_config = {}
        save_path = settings.gost_config_save_path
        parent = os.path.dirname(save_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(save_path, "w", encoding="utf-8") as f:
            yaml.dump(full_config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

        await client.post("/config/reload")



@router.post("/import")
async def import_proxies(file: UploadFile):
    if not file.filename:
        raise HTTPException(status_code=400, detail="请选择文件")
    fn = file.filename.lower()
    content = await file.read()
    if fn.endswith(".csv"):
        items = parse_csv(content)
    elif fn.endswith((".xlsx", ".xls")):
        items = parse_excel(content)
    else:
        raise HTTPException(status_code=400, detail="请上传 Excel 或 CSV 文件")
    if not items:
        raise HTTPException(status_code=400, detail="未能解析到有效代理行")
    nodes_data = [{"host": i.host, "port": i.port, "protocol": i.protocol, "username": i.username, "password": i.password} for i in items]
    async with async_session() as session:
        await save_proxy_nodes(session, nodes_data)
        nodes = await get_proxy_nodes(session)
    nodes = _filter_syncable(nodes)
    items_for_gost = [
        ProxyItem(host=n.host, port=n.port, protocol=n.protocol or "http", username=n.username or "", password=n.password or "")
        for n in nodes
    ]
    gost_nodes = [_to_gost_node(item, i) for i, item in enumerate(items_for_gost)]
    try:
        await _sync_to_gost(gost_nodes)
    except httpx.HTTPError as e:
        logger.exception("GOST 同步失败（导入）: %s", _format_gost_error(e))
        raw = str(e)
        hint = "无法连接 GOST，请确认 GOST 已启动（./scripts/start-gost.sh）且监听 18081 端口" if ("Connection refused" in raw or "connect" in raw.lower() or "all connection attempts failed" in raw.lower()) else ""
        detail = _format_gost_error(e)
        raise HTTPException(status_code=502, detail=f"GOST 同步失败: {detail}" + (f" 建议: {hint}" if hint else ""))
    return {"ok": True, "count": len(items), "message": f"成功导入 {len(items)} 个代理节点"}


@router.post("/sync")
async def sync_to_gost():
    async with async_session() as session:
        nodes = await get_proxy_nodes(session)
    nodes = _filter_syncable(nodes)
    items = [
        ProxyItem(
            host=n.host,
            port=n.port,
            protocol=n.protocol or "http",
            username=n.username or "",
            password=n.password or "",
        )
        for n in nodes
    ]
    gost_nodes = [_to_gost_node(item, i) for i, item in enumerate(items)]
    try:
        await _sync_to_gost(gost_nodes)
    except httpx.HTTPError as e:
        logger.exception("GOST 同步失败: %s", _format_gost_error(e))
        raw = str(e)
        hint = "无法连接 GOST，请确认 GOST 已启动（./scripts/start-gost.sh）且监听 18081 端口" if ("Connection refused" in raw or "connect" in raw.lower() or "all connection attempts failed" in raw.lower()) else ""
        detail = _format_gost_error(e)
        raise HTTPException(status_code=502, detail=f"GOST 同步失败: {detail}" + (f" 建议: {hint}" if hint else ""))
    return {"ok": True, "count": len(items), "message": f"成功同步 {len(items)} 个代理到 GOST" if items else "已清空 GOST 代理节点"}


def _node_to_item(n: ProxyNode) -> dict:
    created_at = getattr(n, "created_at", None)
    expires_at = getattr(n, "expires_at", None)
    status = getattr(n, "status", None) or "active"
    return {
        "id": n.id,
        "name": f"proxy-{n.sort_order + 1}",
        "host": n.host,
        "port": n.port,
        "protocol": n.protocol or "http",
        "username": n.username or "",
        "password": n.password or "",
        "addr": f"{n.host}:{n.port}",
        "status": status,
        "created_at": created_at.isoformat() if created_at else None,
        "expires_at": expires_at.isoformat() if expires_at else None,
        "connector": {
            "type": "http" if (n.protocol or "").lower() in ("http", "https") else "socks5",
            **({"auth": {"username": n.username}} if n.username else {}),
        },
    }


class ProxyCreate(BaseModel):
    host: str
    port: int
    protocol: str = "http"
    username: str = ""
    password: str = ""
    expires_at: str | None = None
    status: str = "active"


class ProxyUpdate(BaseModel):
    host: str | None = None
    port: int | None = None
    protocol: str | None = None
    username: str | None = None
    password: str | None = None
    expires_at: str | None = None
    status: str | None = None


class BatchStatusBody(BaseModel):
    ids: list[int]
    status: str  # active | paused


@router.get("/list")
async def list_proxies():
    async with async_session() as session:
        nodes = await get_proxy_nodes(session)
    result = [_node_to_item(n) for n in nodes]
    return {"nodes": result, "count": len(result)}


@router.post("/batch-status")
async def batch_update_status(body: BatchStatusBody):
    if body.status not in ("active", "paused"):
        raise HTTPException(status_code=400, detail="status 须为 active 或 paused")
    if not body.ids:
        return {"ok": True, "updated": 0, "message": "未选择任何代理"}
    async with async_session() as session:
        updated = await batch_update_proxy_status(session, body.ids, body.status)
    async with async_session() as session:
        nodes = await get_proxy_nodes(session)
    nodes = _filter_syncable(nodes)
    items = [
        ProxyItem(host=n.host, port=n.port, protocol=n.protocol or "http", username=n.username or "", password=n.password or "")
        for n in nodes
    ]
    gost_nodes = [_to_gost_node(item, i) for i, item in enumerate(items)]
    try:
        await _sync_to_gost(gost_nodes)
    except httpx.HTTPError as e:
        logger.exception("批量更新状态后同步 GOST 失败: %s", _format_gost_error(e))
        raise HTTPException(status_code=502, detail=f"状态已更新，但同步到 GOST 失败: {_format_gost_error(e)}")
    return {"ok": True, "updated": updated, "message": f"已更新 {updated} 个代理状态并已同步到 GOST"}


@router.get("/{node_id}")
async def get_proxy(node_id: int):
    async with async_session() as session:
        node = await get_proxy_node(session, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="代理不存在")
    return _node_to_item(node)


@router.post("", status_code=201)
async def create_proxy(body: ProxyCreate):
    async with async_session() as session:
        node = await create_proxy_node(
            session,
            {
                "host": body.host,
                "port": body.port,
                "protocol": body.protocol,
                "username": body.username,
                "password": body.password,
                "expires_at": body.expires_at,
                "status": body.status,
            },
        )
    return _node_to_item(node)


@router.put("/{node_id}")
async def update_proxy(node_id: int, body: ProxyUpdate):
    dumped = body.model_dump(exclude_unset=True)
    payload = {k: v for k, v in dumped.items() if k not in ("expires_at", "status") and v is not None}
    if "expires_at" in dumped:
        payload["expires_at"] = dumped["expires_at"]
    if "status" in dumped:
        payload["status"] = dumped["status"]
    async with async_session() as session:
        node = await update_proxy_node(session, node_id, payload)
    if not node:
        raise HTTPException(status_code=404, detail="代理不存在")
    return _node_to_item(node)


@router.delete("/{node_id}", status_code=204)
async def delete_proxy(node_id: int):
    async with async_session() as session:
        ok = await delete_proxy_node(session, node_id)
    if not ok:
        raise HTTPException(status_code=404, detail="代理不存在")
