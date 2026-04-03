"""GOST API 代理，转发请求到 GOST 服务。

接口与路径参考 gost_proxy/agent/gost_client.py，与 Swagger 一致：
CONFIG_PREFIX=/config，GET/POST /config, /config/chains, /config/hops 等。
Swagger: https://api.gost.run/swagger-ui/?url=/docs/swagger.yaml
"""
import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.api.auth import get_current_user
from app.config import settings

router = APIRouter(dependencies=[Depends(get_current_user)])

# 与 gost.yml 中 api.pathPrefix 一致，base 指向 /api，下接 /config 等
_GOST_CONFIG_BASE = "/config"


def get_gost_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=f"{settings.gost_api_url}/api",
        auth=(settings.gost_api_user, settings.gost_api_pass),
        timeout=30.0,
        trust_env=False,
    )


# --- 以下路径与 Swagger paths 一致 ---

@router.get("/config")
async def get_config():
    """GET /config - Get current config."""
    async with get_gost_client() as client:
        try:
            r = await client.get(_GOST_CONFIG_BASE)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.get("/chains")
async def get_chains():
    """GET /config/chains - Get chain list."""
    async with get_gost_client() as client:
        try:
            r = await client.get(f"{_GOST_CONFIG_BASE}/chains")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.get("/hops")
async def get_hops():
    """GET /config/hops - Get hop list."""
    async with get_gost_client() as client:
        try:
            r = await client.get(f"{_GOST_CONFIG_BASE}/hops")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.get("/hops/{hop}")
async def get_hop(hop: str):
    """GET /config/hops/{hop} - Get hop by name."""
    async with get_gost_client() as client:
        try:
            r = await client.get(f"{_GOST_CONFIG_BASE}/hops/{hop}")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise HTTPException(status_code=404, detail="Hop 不存在")
            raise
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.put("/hops/{hop}")
async def update_hop(hop: str, data: dict):
    """PUT /config/hops/{hop} - Update hop by name (body: HopConfig)."""
    async with get_gost_client() as client:
        try:
            r = await client.put(f"{_GOST_CONFIG_BASE}/hops/{hop}", json=data)
            r.raise_for_status()
            await client.post(f"{_GOST_CONFIG_BASE}/reload")
            return {"ok": True}
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")
