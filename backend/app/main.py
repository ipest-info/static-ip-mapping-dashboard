from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, proxies, gost, mappings
from app.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title="GOST WebUI", description="静态代理IP池管理", lifespan=lifespan)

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
