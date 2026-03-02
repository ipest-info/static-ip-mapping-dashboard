"""代理 IP 池管理 - 数据库持久化 + Excel/CSV 导入"""
import csv
import io
import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.api.gost import get_gost_client
from app.database import async_session
from app.crud import get_proxy_nodes, save_proxy_nodes
from app.database import ProxyNode

router = APIRouter(dependencies=[Depends(get_current_user)])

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
    connector: dict = {"type": "http" if item.protocol in ("http", "https") else "socks5"}
    if item.username or item.password:
        connector["auth"] = {"username": item.username, "password": item.password}
    return {
        "name": f"proxy-{index + 1}",
        "addr": f"{item.host}:{item.port}",
        "connector": connector,
        "dialer": {"type": "tcp"},
    }


async def _sync_to_gost(nodes: list[dict]) -> None:
    if not nodes:
        return
    hop_data = {
        "name": "hop-0",
        "selector": {"strategy": "hash", "maxFails": 3, "failTimeout": "60s"},
        "nodes": nodes,
    }
    client = get_gost_client()
    async with client:
        r = await client.put("/config/hops/hop-0", json=hop_data)
        r.raise_for_status()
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
    gost_nodes = [_to_gost_node(item, i) for i, item in enumerate(items)]
    async with async_session() as session:
        await save_proxy_nodes(session, nodes_data)
    try:
        await _sync_to_gost(gost_nodes)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"GOST 同步失败: {str(e)}")
    return {"ok": True, "count": len(items), "message": f"成功导入 {len(items)} 个代理节点"}


@router.post("/sync")
async def sync_to_gost():
    async with async_session() as session:
        nodes = await get_proxy_nodes(session)
    if not nodes:
        raise HTTPException(status_code=400, detail="暂无代理节点，请先导入")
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
        raise HTTPException(status_code=502, detail=f"GOST 同步失败: {str(e)}")
    return {"ok": True, "count": len(items), "message": f"成功同步 {len(items)} 个代理到 GOST"}


@router.get("/list")
async def list_proxies():
    async with async_session() as session:
        nodes = await get_proxy_nodes(session)
    result = [
        {
            "id": n.id,
            "name": f"proxy-{n.sort_order + 1}",
            "addr": f"{n.host}:{n.port}",
            "connector": {
                "type": "http" if n.protocol in ("http", "https") else "socks5",
                **({"auth": {"username": n.username}} if n.username else {}),
            },
        }
        for n in nodes
    ]
    return {"nodes": result, "count": len(result)}
