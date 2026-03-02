"""PC IP -> 代理节点映射计算（与 GOST Hash 策略一致）"""
import hashlib


def _hash_client_ip(ip: str) -> int:
    """与 GOST hash 策略兼容的哈希（基于客户端 IP）"""
    h = hashlib.md5(ip.encode()).digest()
    return int.from_bytes(h[:4], "big") & 0x7FFFFFFF


def get_proxy_index_for_ip(ip: str, node_count: int) -> int:
    """根据源 IP 计算应使用的代理节点索引（0 到 node_count-1）"""
    if node_count <= 0:
        return 0
    return _hash_client_ip(ip) % node_count


def expand_ip_range(ip_or_range: str) -> list[str]:
    """展开 IP 或网段为单个 IP 列表（最多 256 个）"""
    ip_or_range = ip_or_range.strip()
    if "/" in ip_or_range:
        try:
            net = __import__("ipaddress").ip_network(ip_or_range, strict=False)
            return [str(ip) for ip in list(net.hosts())[:256]]
        except Exception:
            return [ip_or_range] if ip_or_range else []
    return [ip_or_range] if ip_or_range else []
