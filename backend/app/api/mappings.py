"""PC IP <-> 代理映射管理与查看"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.api.auth import get_current_user
from app.database import async_session, PcIp, ProxyNode
from app.crud import get_proxy_nodes, get_pc_ips, add_pc_ip, delete_pc_ip, batch_add_pc_ips, get_overrides, set_override
from app.mapping import get_proxy_index_for_ip, expand_ip_range

router = APIRouter(dependencies=[Depends(get_current_user)])

# 与 proxies 中一致：仅同步未过期且启用的代理
def _filter_syncable(nodes):
    from datetime import datetime
    now = datetime.now()
    out = []
    for n in nodes:
        if (getattr(n, "status", None) or "active") != "active":
            continue
        exp = getattr(n, "expires_at", None)
        if exp is not None and exp <= now:
            continue
        out.append(n)
    return out


class PcAddRequest(BaseModel):
    ip_or_range: str
    remark: str = ""


class PcBatchAddRequest(BaseModel):
    items: list[dict]  # [{ip_or_range, remark}]


class OverrideRequest(BaseModel):
    proxy_node_id: Optional[int] = None


@router.get("/list")
async def list_mappings():
    """获取 PC IP -> 代理 映射表（含自动计算与手动覆盖）"""
    async with async_session() as session:
        proxies = await get_proxy_nodes(session)
        pc_list = await get_pc_ips(session)
        overrides = await get_overrides(session)
    proxy_list = [{"id": p.id, "name": f"proxy-{p.sort_order + 1}", "addr": f"{p.host}:{p.port}"} for p in proxies]
    mappings = []
    for pc in pc_list:
        override_proxy_id = overrides.get(pc.id)
        if override_proxy_id is not None:
            proxy = next((p for p in proxy_list if p["id"] == override_proxy_id), None)
            mappings.append({
                "pc_ip": pc.ip_or_range,
                "pc_ip_id": pc.id,
                "remark": pc.remark,
                "proxy": proxy,
                "proxy_id": override_proxy_id,
                "is_override": True,
            })
        else:
            sample_ip = expand_ip_range(pc.ip_or_range)
            ip = sample_ip[0] if sample_ip else pc.ip_or_range
            idx = get_proxy_index_for_ip(ip, len(proxy_list))
            proxy = proxy_list[idx] if proxy_list else None
            mappings.append({
                "pc_ip": pc.ip_or_range,
                "pc_ip_id": pc.id,
                "remark": pc.remark,
                "proxy": proxy,
                "proxy_id": proxy["id"] if proxy else None,
                "is_override": False,
            })
    return {"mappings": mappings, "proxies": proxy_list, "pc_list": [{"id": p.id, "ip_or_range": p.ip_or_range, "remark": p.remark} for p in pc_list]}


@router.get("/pc-list")
async def get_pc_list():
    async with async_session() as session:
        pc_list = await get_pc_ips(session)
    return {"items": [{"id": p.id, "ip_or_range": p.ip_or_range, "remark": p.remark} for p in pc_list]}


@router.post("/pc")
async def add_pc(req: PcAddRequest):
    async with async_session() as session:
        try:
            pc = await add_pc_ip(session, req.ip_or_range, req.remark)
            return {"id": pc.id, "ip_or_range": pc.ip_or_range, "remark": pc.remark}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))


@router.post("/pc/batch")
async def batch_add_pc(req: PcBatchAddRequest):
    async with async_session() as session:
        count = await batch_add_pc_ips(session, req.items)
    return {"count": count, "message": f"成功添加 {count} 个"}


@router.delete("/pc/{pc_id}")
async def remove_pc(pc_id: int):
    async with async_session() as session:
        ok = await delete_pc_ip(session, pc_id)
    if not ok:
        raise HTTPException(status_code=404, detail="不存在")
    return {"ok": True}


@router.put("/override/{pc_id}")
async def set_mapping_override(pc_id: int, req: OverrideRequest):
    async with async_session() as session:
        if req.proxy_node_id is not None:
            r = await session.execute(select(ProxyNode).where(ProxyNode.id == req.proxy_node_id))
            if not r.scalar_one_or_none():
                raise HTTPException(status_code=400, detail="代理节点不存在")
        r = await session.execute(select(PcIp).where(PcIp.id == pc_id))
        if not r.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="PC 不存在")
        await set_override(session, pc_id, req.proxy_node_id)
    return {"ok": True}


@router.get("/iptables-overrides")
async def get_iptables_overrides():
    """返回 PC 覆盖规则，供 iptables 脚本使用：源网段 -> 端口 12346+proxy_index。"""
    from app.api.proxies import GOST_OVERRIDE_BASE_PORT
    async with async_session() as session:
        proxies = await get_proxy_nodes(session)
        pc_list = await get_pc_ips(session)
        overrides = await get_overrides(session)
    proxies = _filter_syncable(proxies)
    node_id_to_index = {p.id: i for i, p in enumerate(proxies)}
    result = []
    for pc in pc_list:
        proxy_node_id = overrides.get(pc.id)
        if proxy_node_id is None:
            continue
        idx = node_id_to_index.get(proxy_node_id)
        if idx is None:
            continue
        result.append({"source": pc.ip_or_range.strip(), "proxy_index": idx})
    return {
        "base_port": GOST_OVERRIDE_BASE_PORT,
        "overrides": result,
    }
