"""数据库 CRUD"""
import ipaddress
from datetime import datetime
from typing import Optional
from sqlalchemy import select, func, String, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AdminUser, ProxyNode, PcIp, MappingOverride
from app.security import hash_password

if __name__ == "__main__":
    print(hash_password("admin123"))


def proxy_node_key(host: str, port: int) -> tuple[str, int]:
    return (str(host).strip().lower(), int(port))


async def find_proxy_node_by_host_port(
    session: AsyncSession, host: str, port: int
) -> Optional[ProxyNode]:
    kh, kp = proxy_node_key(host, port)
    r = await session.execute(
        select(ProxyNode).where(
            func.lower(ProxyNode.host) == kh,
            ProxyNode.port == kp,
        )
    )
    nodes = list(r.scalars().all())
    return nodes[0] if nodes else None


async def get_proxy_nodes(
    session: AsyncSession,
    *,
    search: str = "",
    status: str = "",
    offset: int = 0,
    limit: int = 0,
) -> list[ProxyNode]:
    stmt = select(ProxyNode)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            (ProxyNode.host.ilike(pattern)) | (ProxyNode.port.cast(String).ilike(pattern))
        )
    if status and status in ("active", "paused"):
        stmt = stmt.where(ProxyNode.status == status)
    stmt = stmt.order_by(ProxyNode.sort_order, ProxyNode.id)
    if limit > 0:
        stmt = stmt.offset(offset).limit(limit)
    r = await session.execute(stmt)
    return list(r.scalars().all())


async def count_proxy_nodes(
    session: AsyncSession,
    *,
    search: str = "",
    status: str = "",
) -> int:
    stmt = select(func.count(ProxyNode.id))
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            (ProxyNode.host.ilike(pattern)) | (ProxyNode.port.cast(String).ilike(pattern))
        )
    if status and status in ("active", "paused"):
        stmt = stmt.where(ProxyNode.status == status)
    r = await session.execute(stmt)
    return r.scalar() or 0


async def get_proxy_node(session: AsyncSession, node_id: int) -> Optional[ProxyNode]:
    r = await session.execute(select(ProxyNode).where(ProxyNode.id == node_id))
    return r.scalar_one_or_none()


def _parse_expires(v) -> Optional[datetime]:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, str) and v.strip():
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


async def create_proxy_node(session: AsyncSession, item: dict) -> ProxyNode:
    if await find_proxy_node_by_host_port(session, item["host"], item["port"]):
        raise ValueError(f"该地址+端口已存在: {item['host']}:{item['port']}")
    max_order = await session.execute(select(func.coalesce(func.max(ProxyNode.sort_order), -1)))
    next_order = (max_order.scalar() or 0) + 1
    n = ProxyNode(
        host=item["host"],
        region=item.get("region", ""),
        port=item["port"],
        protocol=item.get("protocol", "http"),
        username=item.get("username", ""),
        password=item.get("password", ""),
        sort_order=next_order,
        expires_at=_parse_expires(item.get("expires_at")),
        status=item.get("status", "active"),
    )
    session.add(n)
    await session.commit()
    await session.refresh(n)
    return n


async def update_proxy_node(session: AsyncSession, node_id: int, item: dict) -> Optional[ProxyNode]:
    node = await get_proxy_node(session, node_id)
    if not node:
        return None
    new_host = item["host"] if "host" in item else node.host
    new_port = item["port"] if "port" in item else node.port
    if "host" in item or "port" in item:
        other = await find_proxy_node_by_host_port(session, new_host, new_port)
        if other and other.id != node_id:
            raise ValueError(f"该地址+端口已存在: {new_host}:{new_port}")
    if "host" in item:
        node.host = item["host"]
    if "region" in item:
        node.region = item["region"]
    if "port" in item:
        node.port = item["port"]
    if "protocol" in item:
        node.protocol = item["protocol"]
    if "username" in item:
        node.username = item["username"]
    if "password" in item:
        node.password = item["password"]
    if "expires_at" in item:
        node.expires_at = _parse_expires(item["expires_at"])
    if "status" in item and item["status"] in ("active", "paused"):
        node.status = item["status"]
    await session.commit()
    await session.refresh(node)
    return node


async def batch_update_proxy_status(session: AsyncSession, node_ids: list[int], status: str) -> int:
    if status not in ("active", "paused") or not node_ids:
        return 0
    count = 0
    for nid in node_ids:
        node = await get_proxy_node(session, nid)
        if node:
            node.status = status
            count += 1
    await session.commit()
    return count


async def _delete_mapping_overrides_for_proxy(session: AsyncSession, node_id: int) -> None:
    await session.execute(
        delete(MappingOverride).where(MappingOverride.proxy_node_id == node_id)
    )


async def batch_delete_proxy_nodes(session: AsyncSession, node_ids: list[int]) -> int:
    if not node_ids:
        return 0
    count = 0
    for nid in node_ids:
        node = await get_proxy_node(session, nid)
        if node:
            await _delete_mapping_overrides_for_proxy(session, nid)
            await session.delete(node)
            count += 1
    await session.commit()
    return count


async def delete_proxy_node(session: AsyncSession, node_id: int) -> bool:
    node = await get_proxy_node(session, node_id)
    if not node:
        return False
    await _delete_mapping_overrides_for_proxy(session, node_id)
    await session.delete(node)
    await session.commit()
    return True


async def upsert_proxy_nodes(
    session: AsyncSession, items: list[dict]
) -> tuple[list[ProxyNode], int, int, list[str]]:
    """按 host+port 合并：存在则更新，不存在则新增；不删除未出现在 items 中的记录。"""
    warnings: list[str] = []
    r = await session.execute(select(ProxyNode))
    by_key: dict[tuple[str, int], ProxyNode] = {}
    for n in r.scalars().all():
        k = proxy_node_key(n.host, n.port)
        if k in by_key:
            warnings.append(
                f"库内存在重复代理 {n.host}:{n.port}（id={by_key[k].id} 与 id={n.id}），将更新 id={by_key[k].id}"
            )
        else:
            by_key[k] = n

    max_order_r = await session.execute(select(func.coalesce(func.max(ProxyNode.sort_order), -1)))
    next_order = (max_order_r.scalar() or 0) + 1

    created = 0
    updated = 0
    touched: list[ProxyNode] = []

    for item in items:
        k = proxy_node_key(item["host"], item["port"])
        node = by_key.get(k)
        if node:
            node.region = item.get("region", "")
            node.protocol = item.get("protocol", "http")
            node.username = item.get("username", "")
            node.password = item.get("password", "")
            updated += 1
            touched.append(node)
        else:
            n = ProxyNode(
                host=str(item["host"]).strip(),
                region=item.get("region", ""),
                port=item["port"],
                protocol=item.get("protocol", "http"),
                username=item.get("username", ""),
                password=item.get("password", ""),
                sort_order=next_order,
                status=item.get("status", "active"),
            )
            next_order += 1
            session.add(n)
            by_key[k] = n
            created += 1
            touched.append(n)

    await session.commit()
    for n in touched:
        await session.refresh(n)
    return touched, created, updated, warnings


async def set_proxy_health(
    session: AsyncSession,
    node_id: int,
    *,
    checked_at: datetime,
    ok: bool,
    latency_ms: int | None,
    error: str | None,
) -> bool:
    node = await get_proxy_node(session, node_id)
    if not node:
        return False
    setattr(node, "last_check_at", checked_at)
    setattr(node, "last_ok", 1 if ok else 0)
    setattr(node, "last_latency_ms", int(latency_ms) if latency_ms is not None else None)
    setattr(node, "last_error", (error or "")[:2000] if error else None)
    return True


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


async def batch_delete_pc_ips(session: AsyncSession, pc_ids: list[int]) -> int:
    if not pc_ids:
        return 0
    count = 0
    for pid in pc_ids:
        r = await session.execute(select(PcIp).where(PcIp.id == pid))
        pc = r.scalar_one_or_none()
        if pc:
            # 先删除关联的覆盖记录
            await session.execute(MappingOverride.__table__.delete().where(MappingOverride.pc_ip_id == pid))
            await session.delete(pc)
            count += 1
    await session.commit()
    return count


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


async def get_admin_by_username(session: AsyncSession, username: str) -> Optional[AdminUser]:
    r = await session.execute(select(AdminUser).where(AdminUser.username == username))
    return r.scalar_one_or_none()


async def update_admin_password(session: AsyncSession, username: str, new_password: str) -> bool:
    admin = await get_admin_by_username(session, username)
    if not admin:
        return False
    admin.password = hash_password(new_password)
    await session.commit()
    return True


async def get_overrides(session: AsyncSession) -> dict[int, int]:  # pc_ip_id -> proxy_node_id
    r = await session.execute(select(MappingOverride))
    return {row.pc_ip_id: row.proxy_node_id for row in r.scalars().all()}


async def set_override(session: AsyncSession, pc_ip_id: int, proxy_node_id: Optional[int]) -> bool:
    await session.execute(MappingOverride.__table__.delete().where(MappingOverride.pc_ip_id == pc_ip_id))
    if proxy_node_id is not None:
        session.add(MappingOverride(pc_ip_id=pc_ip_id, proxy_node_id=proxy_node_id))
    await session.commit()
    return True
