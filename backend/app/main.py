import logging
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.api import auth, proxies, gost, mappings, net
from app.config import settings
from app.database import init_db
from app.proxy_health import run_periodic

logger = logging.getLogger(__name__)


class LogResponseMiddleware(BaseHTTPMiddleware):
    """打印所有接口的请求与返回结果。"""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        method = request.method
        status = response.status_code
        body_preview = ""
        if hasattr(response, "body_iterator"):
            body_chunks = []
            async for chunk in response.body_iterator:
                body_chunks.append(chunk)
            body = b"".join(body_chunks)
            try:
                body_preview = body.decode("utf-8", errors="replace")[:1500]
            except Exception:
                body_preview = repr(body)[:500]
            logger.info("[%s %s] -> %s 返回: %s", method, path, status, body_preview)
            return Response(
                content=body,
                status_code=status,
                headers=dict(response.headers),
                media_type=response.media_type,
            )
        elif hasattr(response, "body") and response.body:
            try:
                body_preview = response.body.decode("utf-8", errors="replace")[:1500]
            except Exception:
                body_preview = repr(response.body)[:500]
            logger.info("[%s %s] -> %s 返回: %s", method, path, status, body_preview)
        else:
            logger.info("[%s %s] -> %s", method, path, status)
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    if settings.secret_key == "change-me-in-production":
        logger.warning("⚠️  SECRET_KEY 仍为默认值，生产环境请务必修改！设置环境变量 SECRET_KEY 为随机字符串。")
    stop_event = asyncio.Event()
    task = asyncio.create_task(run_periodic(stop_event))
    app.state.proxy_health_stop_event = stop_event
    app.state.proxy_health_task = task
    yield
    stop_event.set()
    try:
        await asyncio.wait_for(task, timeout=5)
    except Exception:
        task.cancel()


app = FastAPI(title="GOST WebUI", description="静态代理IP池管理", lifespan=lifespan)

app.add_middleware(LogResponseMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(proxies.router, prefix="/api/proxies", tags=["proxies"])
app.include_router(mappings.router, prefix="/api/mappings", tags=["mappings"])
app.include_router(gost.router, prefix="/api/gost", tags=["gost"])
app.include_router(net.router, prefix="/api/net", tags=["net"])


@app.get("/api/health")
def health():
    return {"status": "ok"}
