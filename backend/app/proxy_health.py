from __future__ import annotations

import asyncio
import logging
import socket
import time
from dataclasses import dataclass
from datetime import datetime

import httpx

from app.config import settings
from app.crud import get_proxy_nodes, set_proxy_health
from app.database import async_session, ProxyNode

logger = logging.getLogger(__name__)


@dataclass
class CheckResult:
    ok: bool
    latency_ms: int | None
    error: str | None


@dataclass(frozen=True)
class HealthProbeTarget:
    """探活용只读快照：勿在并发探测中共用 ORM Session / 实体。"""

    id: int
    host: str
    port: int
    protocol: str
    username: str
    password: str


def _now() -> datetime:
    return datetime.now()


def _is_expired(node: ProxyNode, now: datetime) -> bool:
    exp = getattr(node, "expires_at", None)
    return exp is not None and exp <= now


def _proxy_url(target: HealthProbeTarget) -> str:
    proto = (target.protocol or "http").lower().strip()
    user = (target.username or "").strip()
    pw = (target.password or "").strip()
    auth = ""
    if user or pw:
        auth = f"{user}:{pw}@"
    return f"{proto}://{auth}{target.host}:{target.port}"


async def _tcp_connect_check(host: str, port: int, timeout_s: float) -> CheckResult:
    start = time.perf_counter()
    try:
        await asyncio.wait_for(asyncio.open_connection(host=host, port=port), timeout=timeout_s)
        latency = int((time.perf_counter() - start) * 1000)
        return CheckResult(ok=True, latency_ms=latency, error=None)
    except Exception as e:
        latency = int((time.perf_counter() - start) * 1000)
        return CheckResult(ok=False, latency_ms=latency, error=str(e)[:1000])


async def check_one(target: HealthProbeTarget) -> CheckResult:
    timeout_s = max(1, int(settings.proxy_health_timeout_seconds))
    probe_url = settings.proxy_health_probe_url
    proto = (target.protocol or "http").lower()

    # SOCKS 需要额外依赖；为避免线上直接炸任务，这里对 socks5 做 TCP 探测兜底
    if proto.startswith("socks"):
        return await _tcp_connect_check(target.host, int(target.port), timeout_s)

    proxy = _proxy_url(target)
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            proxy=proxy,
            timeout=httpx.Timeout(timeout_s),
            follow_redirects=True,
        ) as client:
            r = await client.get(probe_url)
            r.raise_for_status()
        latency = int((time.perf_counter() - start) * 1000)
        return CheckResult(ok=True, latency_ms=latency, error=None)
    except (httpx.HTTPError, socket.gaierror, OSError) as e:
        latency = int((time.perf_counter() - start) * 1000)
        return CheckResult(ok=False, latency_ms=latency, error=str(e)[:1000])


async def check_all_once() -> int:
    now = _now()
    async with async_session() as session:
        nodes = await get_proxy_nodes(session)

        targets: list[HealthProbeTarget] = []
        for n in nodes:
            status = (getattr(n, "status", None) or "active").lower()
            if status != "active":
                continue
            if _is_expired(n, now):
                continue
            targets.append(
                HealthProbeTarget(
                    id=n.id,
                    host=n.host,
                    port=int(n.port),
                    protocol=n.protocol or "http",
                    username=n.username or "",
                    password=n.password or "",
                )
            )

    if not targets:
        return 0

    sem = asyncio.Semaphore(max(1, int(settings.proxy_health_concurrency)))

    async def _probe(t: HealthProbeTarget) -> tuple[int, CheckResult]:
        async with sem:
            res = await check_one(t)
            return t.id, res

    results: list[tuple[int, CheckResult]] = await asyncio.gather(*[_probe(t) for t in targets])

    async with async_session() as session:
        for node_id, res in results:
            await set_proxy_health(
                session=session,
                node_id=node_id,
                checked_at=now,
                ok=res.ok,
                latency_ms=res.latency_ms,
                error=res.error,
            )
        await session.commit()
    return len(targets)


async def run_periodic(stop_event: asyncio.Event) -> None:
    if not settings.proxy_health_enabled:
        logger.info("代理健康检查已禁用")
        return

    interval = max(5, int(settings.proxy_health_interval_seconds))
    logger.info("代理健康检查后台任务启动 interval=%ss timeout=%ss", interval, settings.proxy_health_timeout_seconds)

    while not stop_event.is_set():
        try:
            checked = await check_all_once()
            logger.info("代理健康检查完成 checked=%s", checked)
        except Exception:
            logger.exception("代理健康检查异常")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass

