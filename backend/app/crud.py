"""数据库 CRUD"""
import ipaddress
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import ProxyNode, PcIp, MappingOverride


async def get_proxy_nodes(session: AsyncSession) -> list[ProxyNode]:
    r = await session.execute(select(ProxyNode).order_by(ProxyNode.sort_order, ProxyNode.id))
    return list(r.scalars().all())


async def save_proxy_nodes(session: AsyncSession, items: list[dict]) -> list[ProxyNode]:
    await session.execute(ProxyNode.__table__.delete())
    nodes = []
    for i, item in enumerate(items):
        n = ProxyNode(
            host=item["host"],
            port=item["port"],
            protocol=item.get("protocol", "http"),
            username=item.get("username", ""),
            password=item.get("password", ""),
            sort_order=i,
        )
        session.add(n)
        nodes.append(n)
    await session.commit()
    for n in nodes:
        await session.refresh(n)
    return nodes


async def get_pc_ips(session: AsyncSession) -> list[PcIp]:
    r = await session.execute(select(PcIp).order_by(PcIp.id))
    return list(r.scalars().all())


async def add_pc_ip(session: AsyncSession, ip_or_range: str, remark: str = "") -> PcIp:
    ip_or_range = ip_or_range.strip()
    if not ip_or_range:
        raise ValueError("IP 不能为空")
    try:
        if "/" in ip_or_range:
            ipaddress.ip_network(ip_or_range, strict=False)
        else:
            ipaddress.ip_address(ip_or_range)
    except ValueError:
        raise ValueError(f"无效的 IP 或网段: {ip_or_range}")
    pc = PcIp(ip_or_range=ip_or_range, remark=remark)
    session.add(pc)
    await session.commit()
    await session.refresh(pc)
    return pc


async def delete_pc_ip(session: AsyncSession, pc_id: int) -> bool:
    r = await session.execute(select(PcIp).where(PcIp.id == pc_id))
    pc = r.scalar_one_or_none()
    if not pc:
        return False
    await session.execute(MappingOverride.__table__.delete().where(MappingOverride.pc_ip_id == pc_id))
    await session.delete(pc)
    await session.commit()
    return True


async def batch_add_pc_ips(session: AsyncSession, items: list[dict]) -> int:
    count = 0
    for item in items:
        ip_or_range = (item.get("ip_or_range") or item.get("ip") or "").strip()
        remark = (item.get("remark") or "").strip()
        if not ip_or_range:
            continue
        try:
            if "/" in ip_or_range:
                ipaddress.ip_network(ip_or_range, strict=False)
            else:
                ipaddress.ip_address(ip_or_range)
        except ValueError:
            continue
        existing = await session.execute(select(PcIp).where(PcIp.ip_or_range == ip_or_range))
        if existing.scalar_one_or_none():
            continue
        session.add(PcIp(ip_or_range=ip_or_range, remark=remark))
        count += 1
    await session.commit()
    return count


async def get_overrides(session: AsyncSession) -> dict[int, int]:  # pc_ip_id -> proxy_node_id
    r = await session.execute(select(MappingOverride))
    return {row.pc_ip_id: row.proxy_node_id for row in r.scalars().all()}


async def set_override(session: AsyncSession, pc_ip_id: int, proxy_node_id: Optional[int]) -> bool:
    await session.execute(MappingOverride.__table__.delete().where(MappingOverride.pc_ip_id == pc_ip_id))
    if proxy_node_id is not None:
        session.add(MappingOverride(pc_ip_id=pc_ip_id, proxy_node_id=proxy_node_id))
    await session.commit()
    return True
