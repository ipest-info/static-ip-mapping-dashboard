import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.api import auth, proxies, gost, mappings
from app.database import init_db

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
    yield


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


@app.get("/api/health")
def health():
    return {"status": "ok"}
