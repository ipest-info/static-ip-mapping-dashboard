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
import json
import logging
import os
from datetime import datetime

import httpx
import yaml
from fastapi import APIRouter, Depends, HTTPException, UploadFile, Query
from fastapi.responses import Response
from pydantic import BaseModel
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.api.gost import get_gost_client
from app.config import settings
from app.proxy_health import check_all_once
from app.database import async_session
from app.crud import (
    get_proxy_nodes,
    upsert_proxy_nodes,
    get_proxy_node,
    create_proxy_node,
    update_proxy_node,
    delete_proxy_node,
    batch_update_proxy_status,
    batch_delete_proxy_nodes,
    count_proxy_nodes,
)
from app.database import ProxyNode

router = APIRouter(dependencies=[Depends(get_current_user)])
logger = logging.getLogger(__name__)


_IMPORT_TEMPLATE_CSV = (
    "地址,端口,协议,账号,密码,地区\n"
    "proxy1.example.com,8080,http,user1,pass1,上海\n"
    "192.168.1.100,1080,socks5,user2,pass2,内网-办公室\n"
)


@router.get("/import-template")
def download_import_template():
    """
    下载代理池导入模板（CSV，UTF-8 BOM）。
    注意：路由受 get_current_user 保护，需要登录后携带 JWT。
    """
    content = _IMPORT_TEMPLATE_CSV.encode("utf-8-sig")
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": "attachment; filename=\"proxy-template.csv\"; filename*=UTF-8''proxy-template.csv"
        },
    )

# 同步时响应体最大日志长度
_SYNC_LOG_BODY_MAX = 2000


def _log_gost_response(r: httpx.Response, method: str, path: str, req_body: str | None = None) -> None:
    """打印 GOST 请求与响应，便于排查同步问题。"""
    try:
        body = r.text
        if len(body) > _SYNC_LOG_BODY_MAX:
            body = body[: _SYNC_LOG_BODY_MAX] + "...(truncated)"
    except Exception:
        body = "(无法读取)"
    logger.info(
        "GOST [%s %s] status=%s | request=%s | response=%s",
        method,
        path,
        r.status_code,
        req_body[:500] + "..." if req_body and len(req_body) > 500 else (req_body or ""),
        body,
    )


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
    "地区": "region", "所在地区": "region",
}


class ProxyItem(BaseModel):
    host: str
    port: int
    protocol: str = "http"
    username: str = ""
    password: str = ""
    region: str = ""


def _get(row: list, i: int):
    try:
        return row[i] if i < len(row) else None
    except (IndexError, TypeError):
        return None


def _normalize_header_cell(h) -> str:
    """去掉首尾空白与 BOM（WPS/Excel 可能产生 \\ufeff 或双重 UTF-8 BOM）。"""
    return str(h or "").strip().strip("\ufeff").strip()


def _parse_rows(header: list[str], rows: list[list]) -> list[ProxyItem]:
    col_map = {}
    for i, h in enumerate(header):
        h_norm = _normalize_header_cell(h)
        key = COL_ALIASES.get(h_norm, h_norm.lower() if h_norm else "")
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
        region = str(_get(row, col_map["region"]) or "").strip() if "region" in col_map else ""
        result.append(
            ProxyItem(
                host=str(host).strip(),
                port=port,
                protocol=protocol,
                username=username,
                password=password,
                region=region,
            )
        )
    return result


def parse_excel(content: bytes) -> list[ProxyItem]:
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    rows = list(wb.active.iter_rows(values_only=True))
    if not rows:
        return []
    header = [_normalize_header_cell(c) for c in rows[0]]
    return _parse_rows(header, rows[1:])


def _decode_csv_bytes(content: bytes) -> str:
    # 部分工具会写入双重 UTF-8 BOM，仅 decode 一次 utf-8-sig 仍会留下 \ufeff 在首列
    while content.startswith(b"\xef\xbb\xbf"):
        content = content[3:]
    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = content.decode("utf-8", errors="replace")
    while text.startswith("\ufeff"):
        text = text[1:]
    return text


def parse_csv(content: bytes) -> list[ProxyItem]:
    text = _decode_csv_bytes(content)
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    return _parse_rows([_normalize_header_cell(c) for c in rows[0]], rows[1:])


def _validate_import_no_duplicates(items: list[ProxyItem]) -> None:
    seen: dict[tuple[str, int], int] = {}
    dup_lines: list[str] = []
    for i, it in enumerate(items):
        row_num = i + 2
        key = (it.host.strip().lower(), it.port)
        if key in seen:
            dup_lines.append(f"第 {seen[key]}、{row_num} 行: {it.host}:{it.port}")
        else:
            seen[key] = row_num
    if dup_lines:
        raise HTTPException(
            status_code=400,
            detail="导入文件存在重复的地址+端口：" + "；".join(dup_lines),
        )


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


# 单节点 chain 端口基址，用于 PC-代理覆盖：源 IP 匹配的流量 TPROXY 到 12346+proxy_index
GOST_OVERRIDE_BASE_PORT = 12346


def _parse_chain_list(resp) -> list:
    """从 GET /config/chains 响应解析出 chain 名称列表。"""
    raw = resp.json() if getattr(resp, "json", None) else {}
    if isinstance(raw, dict) and "data" in raw:
        data = raw["data"]
        if isinstance(data, dict) and "list" in data:
            return [c.get("name", c) if isinstance(c, dict) else str(c) for c in (data["list"] or [])]
    return [c.get("name", c) if isinstance(c, dict) else str(c) for c in raw] if isinstance(raw, list) else []


def _parse_service_list(resp) -> list:
    """从 GET /config/services 响应解析出 service 名称列表。"""
    raw = resp.json() if getattr(resp, "json", None) else {}
    if isinstance(raw, dict) and "data" in raw:
        data = raw["data"]
        if isinstance(data, dict) and "list" in data:
            return [s.get("name", s) if isinstance(s, dict) else str(s) for s in (data["list"] or [])]
    return [s.get("name", s) if isinstance(s, dict) else str(s) for s in raw] if isinstance(raw, list) else []


async def _sync_to_gost(nodes: list[dict]) -> None:
    """同步 chain-0（全部节点 Hash）+ 单节点 chain/service（12346+ 端口）用于 PC 覆盖。"""
    hop_data = {
        "name": "hop-0",
        "selector": {"strategy": "hash", "maxFails": 3, "failTimeout": "60s"},
        "sockopts": {"mark": 100},
        "nodes": nodes,
    }
    client = get_gost_client()
    async with client:
        logger.info("同步到 GOST 开始，节点数=%s", len(nodes))
        r = await client.get("/config/chains/chain-0")
        _log_gost_response(r, "GET", "/config/chains/chain-0")
        if r.status_code == 404:
            chain_data = {"name": "chain-0", "hops": [hop_data]}
            req_json = json.dumps(chain_data, ensure_ascii=False)
            r_create = await client.post("/config/chains", json=chain_data)
            _log_gost_response(r_create, "POST", "/config/chains", req_json)
            r_create.raise_for_status()
        else:
            r.raise_for_status()
            raw = r.json()
            chain = (raw.get("data", raw) if isinstance(raw, dict) else raw) or {}
            if not chain or chain.get("name") != "chain-0":
                chain_data = {"name": "chain-0", "hops": [hop_data]}
                req_json = json.dumps(chain_data, ensure_ascii=False)
                r_create = await client.post("/config/chains", json=chain_data)
                _log_gost_response(r_create, "POST", "/config/chains", req_json)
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
                req_json = json.dumps(put_body, ensure_ascii=False)
                r_put = await client.put("/config/chains/chain-0", json=put_body)
                _log_gost_response(r_put, "PUT", "/config/chains/chain-0", req_json)
                if not r_put.is_success:
                    logger.warning("PUT chain 失败: status=%s body=%s", r_put.status_code, r_put.text[:500])
                r_put.raise_for_status()

        # 单节点 chain + 端口 12346+ 供 iptables PC 覆盖使用
        r_chains = await client.get("/config/chains")
        _log_gost_response(r_chains, "GET", "/config/chains")
        r_chains.raise_for_status()
        chain_names = _parse_chain_list(r_chains)
        r_svcs = await client.get("/config/services")
        _log_gost_response(r_svcs, "GET", "/config/services")
        r_svcs.raise_for_status()
        service_names = _parse_service_list(r_svcs)
        logger.info("同步: 现有 chains=%s services=%s", len(chain_names), len(service_names))

        # 关键：按“现有列表”动态清理，避免残留 chain-65/chain-xx 导致 POST already exists
        for cn in chain_names:
            cn = str(cn or "")
            if cn == "chain-0":
                continue
            if cn.startswith("chain-"):
                rd = await client.delete(f"/config/chains/{cn}")
                _log_gost_response(rd, "DELETE", f"/config/chains/{cn}")
                if rd.status_code != 404:
                    rd.raise_for_status()

        for sn in service_names:
            sn = str(sn or "")
            if sn == "transparent-proxy":
                continue
            if sn.startswith("transparent-proxy-"):
                rd = await client.delete(f"/config/services/{sn}")
                _log_gost_response(rd, "DELETE", f"/config/services/{sn}")
                if rd.status_code != 404:
                    rd.raise_for_status()

        for i, node in enumerate(nodes):
            cn = f"chain-{i + 1}"
            sn = f"transparent-proxy-{i + 1}"
            port = GOST_OVERRIDE_BASE_PORT + i
            hop_single = {
                "name": f"hop-single-{i}",
                "selector": {"strategy": "fifo", "maxFails": 1, "failTimeout": "30s"},
                "sockopts": {"mark": 100},
                "nodes": [node],
            }
            r_chain = await client.post("/config/chains", json={"name": cn, "hops": [hop_single]})
            _log_gost_response(r_chain, "POST", "/config/chains", json.dumps({"name": cn, "hops": [hop_single]}, ensure_ascii=False))
            r_chain.raise_for_status()
            svc = {
                "name": sn,
                "addr": f":{port}",
                "handler": {
                    "type": "red",
                    "chain": cn,
                    "metadata": {"sniffing": True, "sniffing.timeout": "5s", "sniffing.fallback": False, "tproxy": True},
                },
                "listener": {"type": "red", "metadata": {"tproxy": True}},
            }
            r_svc = await client.post("/config/services", json=svc)
            _log_gost_response(r_svc, "POST", "/config/services", json.dumps(svc, ensure_ascii=False))
            r_svc.raise_for_status()

        r_cfg = await client.get("/config", params={"format": "json"})
        _log_gost_response(r_cfg, "GET", "/config?format=json")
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
        logger.info("同步: 配置已写入 %s", save_path)
        # r_reload = await client.post("/config/reload")
        # _log_gost_response(r_reload, "POST", "/config/reload")
        # r_reload.raise_for_status()
        # logger.info("同步到 GOST 完成")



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
    _validate_import_no_duplicates(items)
    nodes_data = [
        {
            "host": i.host,
            "port": i.port,
            "protocol": i.protocol,
            "username": i.username,
            "password": i.password,
            "region": i.region,
        }
        for i in items
    ]
    async with async_session() as session:
        _, created, updated, warnings = await upsert_proxy_nodes(session, nodes_data)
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
        hint = "无法连接 GOST，请确认 GOST 已启动（./scripts/start-gost.sh）且监听 1081 端口" if ("Connection refused" in raw or "connect" in raw.lower() or "all connection attempts failed" in raw.lower()) else ""
        detail = _format_gost_error(e)
        raise HTTPException(status_code=502, detail=f"GOST 同步失败: {detail}" + (f" 建议: {hint}" if hint else ""))
    msg = f"合并导入完成：新增 {created} 条，更新 {updated} 条（共处理 {len(items)} 条）"
    if warnings:
        msg += "；" + "；".join(warnings[:3])
        if len(warnings) > 3:
            msg += f" 等 {len(warnings)} 条提示"
    return {
        "ok": True,
        "count": len(items),
        "created": created,
        "updated": updated,
        "warnings": warnings,
        "message": msg,
    }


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
        hint = "无法连接 GOST，请确认 GOST 已启动（./scripts/start-gost.sh）且监听 1081 端口" if ("Connection refused" in raw or "connect" in raw.lower() or "all connection attempts failed" in raw.lower()) else ""
        detail = _format_gost_error(e)
        raise HTTPException(status_code=502, detail=f"GOST 同步失败: {detail}" + (f" 建议: {hint}" if hint else ""))
    return {"ok": True, "count": len(items), "message": f"成功同步 {len(items)} 个代理到 GOST" if items else "已清空 GOST 代理节点"}


def _node_to_item(n: ProxyNode) -> dict:
    created_at = getattr(n, "created_at", None)
    expires_at = getattr(n, "expires_at", None)
    status = getattr(n, "status", None) or "active"
    last_check_at = getattr(n, "last_check_at", None)
    last_ok = getattr(n, "last_ok", None)
    last_latency_ms = getattr(n, "last_latency_ms", None)
    last_error = getattr(n, "last_error", None)
    return {
        "id": n.id,
        "name": f"proxy-{n.sort_order + 1}",
        "host": n.host,
        "region": getattr(n, "region", "") or "",
        "port": n.port,
        "protocol": n.protocol or "http",
        "username": n.username or "",
        "password": n.password or "",
        "addr": f"{n.host}:{n.port}",
        "status": status,
        "created_at": created_at.isoformat() if created_at else None,
        "expires_at": expires_at.isoformat() if expires_at else None,
        "last_check_at": last_check_at.isoformat() if last_check_at else None,
        "last_ok": bool(last_ok) if last_ok is not None else None,
        "last_latency_ms": last_latency_ms,
        "last_error": last_error,
        "connector": {
            "type": "http" if (n.protocol or "").lower() in ("http", "https") else "socks5",
            **({"auth": {"username": n.username}} if n.username else {}),
        },
    }


class ProxyCreate(BaseModel):
    host: str
    region: str = ""
    port: int
    protocol: str = "http"
    username: str = ""
    password: str = ""
    expires_at: str | None = None
    status: str = "active"


class ProxyUpdate(BaseModel):
    host: str | None = None
    region: str | None = None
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
async def list_proxies(
    search: str = Query("", description="搜索地址/端口"),
    status: str = Query("", description="状态筛选: active/paused"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(50, ge=1, le=200, description="每页数量"),
):
    offset = (page - 1) * page_size
    async with async_session() as session:
        nodes = await get_proxy_nodes(session, search=search, status=status, offset=offset, limit=page_size)
        total = await count_proxy_nodes(session, search=search, status=status)
    result = [_node_to_item(n) for n in nodes]
    return {"nodes": result, "count": len(result), "total": total}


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
        return {
            "ok": True,
            "updated": updated,
            "sync_ok": False,
            "message": f"已更新 {updated} 个代理状态，但同步到 GOST 失败: {_format_gost_error(e)}",
        }
    return {"ok": True, "updated": updated, "sync_ok": True, "message": f"已更新 {updated} 个代理状态并已同步到 GOST"}


class BatchDeleteBody(BaseModel):
    ids: list[int]


@router.post("/batch-delete")
async def batch_delete(body: BatchDeleteBody):
    if not body.ids:
        return {"ok": True, "deleted": 0, "message": "未选择任何代理"}
    async with async_session() as session:
        deleted = await batch_delete_proxy_nodes(session, body.ids)
    # 删除后自动同步到 GOST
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
        logger.exception("批量删除后同步 GOST 失败: %s", _format_gost_error(e))
        return {
            "ok": True,
            "deleted": deleted,
            "sync_ok": False,
            "message": f"已删除 {deleted} 个代理，但同步到 GOST 失败: {_format_gost_error(e)}",
        }
    return {"ok": True, "deleted": deleted, "sync_ok": True, "message": f"已删除 {deleted} 个代理并已同步到 GOST"}


@router.get("/{node_id}")
async def get_proxy(node_id: int):
    async with async_session() as session:
        node = await get_proxy_node(session, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="代理不存在")
    return _node_to_item(node)


@router.post("", status_code=201)
async def create_proxy(body: ProxyCreate):
    try:
        async with async_session() as session:
            node = await create_proxy_node(
                session,
                {
                    "host": body.host,
                    "region": body.region,
                    "port": body.port,
                    "protocol": body.protocol,
                    "username": body.username,
                    "password": body.password,
                    "expires_at": body.expires_at,
                    "status": body.status,
                },
            )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return _node_to_item(node)


@router.put("/{node_id}")
async def update_proxy(node_id: int, body: ProxyUpdate):
    dumped = body.model_dump(exclude_unset=True)
    payload = {k: v for k, v in dumped.items() if k not in ("expires_at", "status") and v is not None}
    if "expires_at" in dumped:
        payload["expires_at"] = dumped["expires_at"]
    if "status" in dumped:
        payload["status"] = dumped["status"]
    try:
        async with async_session() as session:
            node = await update_proxy_node(session, node_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not node:
        raise HTTPException(status_code=404, detail="代理不存在")
    return _node_to_item(node)


@router.delete("/{node_id}", status_code=204)
async def delete_proxy(node_id: int):
    async with async_session() as session:
        ok = await delete_proxy_node(session, node_id)
    if not ok:
        raise HTTPException(status_code=404, detail="代理不存在")


@router.post("/check-now")
async def check_now():
    checked = await check_all_once()
    return {"ok": True, "checked": checked}
