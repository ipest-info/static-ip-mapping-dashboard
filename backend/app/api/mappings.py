"""PC IP <-> 代理映射管理与查看"""
import logging
import os
import subprocess
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.api.auth import get_current_user
from app.config import settings
from app.crud import get_proxy_nodes, get_pc_ips, add_pc_ip, delete_pc_ip, batch_add_pc_ips, batch_delete_pc_ips, get_overrides, set_override
from app.database import async_session, PcIp, ProxyNode
from app.mapping import get_proxy_index_for_ip, expand_ip_range

router = APIRouter(dependencies=[Depends(get_current_user)])
logger = logging.getLogger(__name__)

# 与 proxies 中 GOST_OVERRIDE_BASE_PORT 一致
IPTABLES_OVERRIDE_BASE_PORT = 12346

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


class PcBatchDeleteRequest(BaseModel):
    ids: list[int]


@router.post("/pc/batch-delete")
async def batch_remove_pc(req: PcBatchDeleteRequest):
    if not req.ids:
        return {"ok": True, "deleted": 0, "message": "未选择任何 PC"}
    async with async_session() as session:
        deleted = await batch_delete_pc_ips(session, req.ids)
    return {"ok": True, "deleted": deleted, "message": f"已删除 {deleted} 个 PC"}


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
    # 修改映射后自动应用 iptables 覆盖（避免前端还需要手动点按钮）
    try:
        applied = await apply_iptables_overrides()
        return {"ok": True, "iptables": {"ok": True, **applied}}
    except HTTPException as e:
        # 映射已保存，但脚本执行可能失败（缺 sudo / 非 root / iptables 不可用等）
        return {"ok": True, "iptables": {"ok": False, "error": str(e.detail)}}


@router.get("/iptables-overrides")
async def get_iptables_overrides():
    """返回 PC 覆盖规则（源网段 -> 端口 12346+proxy_index），供调试或外部使用。"""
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
        "base_port": IPTABLES_OVERRIDE_BASE_PORT,
        "overrides": result,
    }


# 与 scripts/iptables-setup.sh 一致，用于生成自包含脚本
_GOST_DEFAULT_PORT = 12345
_GOST_MARK = 100
# 不代理的内网网段，需与 iptables-setup.sh 的 SKIP_NETS 一致
_SKIP_NETS = "127.0.0.0/8 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12"


def _generate_iptables_script_content(
    overrides: list[tuple[str, int]],
    base_port: int,
    *,
    local_output_tproxy: bool,
) -> str:
    """生成完整的 iptables 脚本：含默认 12345 转发 + PC 覆盖（12346+），可单独运行。"""
    lines = [
        "#!/bin/bash",
        "# 由 WebUI 自动生成，请勿手改。含默认透明代理 12345 与 PC-代理覆盖 12346+。",
        "# 需 root 运行。",
        "set -e",
        "",
        f"GOST_PORT={_GOST_DEFAULT_PORT}",
        f"GOST_MARK={_GOST_MARK}",
        "",
        "# 内网网段 + 本机网卡 IPv4 的流量不经过 GOST（与 iptables-setup.sh 一致）",
        f'SKIP_NETS="{_SKIP_NETS}"',
        'while read -r ip; do [ -n "$ip" ] && SKIP_NETS="$SKIP_NETS $ip"; done < <(ip -4 addr show scope global 2>/dev/null | grep -oE "inet [0-9.]+" | awk \'{print $2}\')',
        "",
        "# IPv4 策略路由（TPROXY 用）",
        "ip rule add fwmark 1 lookup 100 2>/dev/null || true",
        "ip route add local default dev lo table 100 2>/dev/null || true",
        "",
        "# DIVERT：已有连接的包打 mark 1 并放行，避免被 TPROXY 二次拦截（文档要求先于 GOST）",
        "iptables -t mangle -N DIVERT 2>/dev/null || iptables -t mangle -F DIVERT",
        "iptables -t mangle -A DIVERT -j MARK --set-mark 1",
        "iptables -t mangle -A DIVERT -j ACCEPT",
        "iptables -t mangle -C PREROUTING -p tcp -m socket -j DIVERT 2>/dev/null || iptables -t mangle -I PREROUTING 1 -p tcp -m socket -j DIVERT",
        "",
        "# 默认链：仅目标为本机 IP 的不转发，其余（含发往局域网）TPROXY 到 12345",
        "iptables -t mangle -N GOST 2>/dev/null || iptables -t mangle -F GOST",
        "for net in $SKIP_NETS; do iptables -t mangle -A GOST -p tcp -d $net -j RETURN; done",
        "iptables -t mangle -A GOST -p tcp -d 255.255.255.255/32 -j RETURN",
        "iptables -t mangle -A GOST -p tcp -m mark --mark $GOST_MARK -j RETURN",
        "iptables -t mangle -A GOST -p tcp -j TPROXY --tproxy-mark 0x1/0x1 --on-port $GOST_PORT",
        "",
        "# 覆盖链：源 IP 匹配的流量 TPROXY 到 12346+proxy_index，未匹配的走默认链",
        "iptables -t mangle -N GOST_OVERRIDE 2>/dev/null || iptables -t mangle -F GOST_OVERRIDE",
        "",
    ]
    for source, idx in overrides:
        if not source:
            continue
        port = base_port + idx
        source_safe = source.replace('"', '\\"')
        lines.append(f'iptables -t mangle -A GOST_OVERRIDE -p tcp -s "{source_safe}" -j TPROXY --tproxy-mark 0x1/0x1 --on-port {port}')
    lines.extend([
        "",
        "# 未匹配覆盖的流量走默认链（12345）",
        "iptables -t mangle -A GOST_OVERRIDE -p tcp -j GOST",
        "",
        "# PREROUTING：DIVERT 已在首位，覆盖链第二位，未匹配的经 -j GOST 走默认 12345",
        "if ! iptables -t mangle -C PREROUTING -p tcp -j GOST_OVERRIDE 2>/dev/null; then",
        "  iptables -t mangle -I PREROUTING 2 -p tcp -j GOST_OVERRIDE",
        "fi",
        "",
    ])
    if local_output_tproxy:
        lines.extend([
            "# 本机流量 OUTPUT：与 iptables-setup.sh 一致，本机发起的 TCP 也可能进 TPROXY",
            "iptables -t mangle -N GOST_LOCAL 2>/dev/null || iptables -t mangle -F GOST_LOCAL",
            "for net in $SKIP_NETS; do iptables -t mangle -A GOST_LOCAL -p tcp -d $net -j RETURN; done",
            "iptables -t mangle -A GOST_LOCAL -p tcp -d 255.255.255.255/32 -j RETURN",
            "iptables -t mangle -A GOST_LOCAL -p tcp -m mark --mark $GOST_MARK -j RETURN",
            "iptables -t mangle -A GOST_LOCAL -p tcp -j MARK --set-mark 1",
            "iptables -t mangle -D OUTPUT -p tcp -j GOST_LOCAL 2>/dev/null || true",
            "iptables -t mangle -A OUTPUT -p tcp -j GOST_LOCAL",
            "",
        ])
    else:
        lines.extend([
            "# 本机出站不挂 GOST_LOCAL（配置 iptables_local_output_tproxy=false；宿主机直连外网/代理池 IP 不被 OUTPUT 劫持）",
            "iptables -t mangle -D OUTPUT -p tcp -j GOST_LOCAL 2>/dev/null || true",
            "",
        ])
    lines.append('echo "iptables 已配置：默认 12345，覆盖规则已应用"')
    return "\n".join(lines)


@router.post("/apply-iptables-overrides")
async def apply_iptables_overrides():
    """生成完整 iptables 覆盖脚本并写入配置路径；若配置开启则用 Python 调用执行（需 root/sudo）。"""
    async with async_session() as session:
        proxies = await get_proxy_nodes(session)
        pc_list = await get_pc_ips(session)
        overrides_map = await get_overrides(session)
    proxies = _filter_syncable(proxies)
    node_id_to_index = {p.id: i for i, p in enumerate(proxies)}
    overrides_list = []
    for pc in pc_list:
        proxy_node_id = overrides_map.get(pc.id)
        if proxy_node_id is None:
            continue
        idx = node_id_to_index.get(proxy_node_id)
        if idx is None:
            continue
        overrides_list.append((pc.ip_or_range.strip(), idx))
    content = _generate_iptables_script_content(
        overrides_list,
        IPTABLES_OVERRIDE_BASE_PORT,
        local_output_tproxy=settings.iptables_local_output_tproxy,
    )
    path = settings.iptables_override_script_path
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    os.chmod(path, 0o750)
    executed = False
    msg = f"脚本已生成并保存至 {path}"
    if settings.iptables_override_auto_apply:
        try:
            subprocess.run(
                ["sudo", "bash", os.path.abspath(path)],
                check=True,
                timeout=30,
                capture_output=True,
                text=True,
            )
            executed = True
            msg += "；已执行成功"
        except subprocess.CalledProcessError as e:
            logger.warning("执行 iptables 脚本失败: %s %s", e.stderr, e)
            raise HTTPException(
                status_code=502,
                detail=f"脚本已保存，但执行失败（需 root/sudo）: {e.stderr or str(e)}",
            )
        except FileNotFoundError:
            raise HTTPException(status_code=502, detail="未找到 sudo，无法自动执行")
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=502, detail="执行脚本超时")
    else:
        msg += "。当前未开启自动执行，请手动运行: sudo bash " + path
    return {"ok": True, "script_path": path, "executed": executed, "message": msg, "overrides_count": len(overrides_list)}
