"""GOST API 代理，转发请求到 GOST 服务"""
import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.api.auth import get_current_user
from app.config import settings

router = APIRouter(dependencies=[Depends(get_current_user)])


def get_gost_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=f"{settings.gost_api_url}/api",
        auth=(settings.gost_api_user, settings.gost_api_pass),
        timeout=30.0,
    )


@router.get("/config")
async def get_config():
    async with get_gost_client() as client:
        try:
            r = await client.get("/config")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.get("/chains")
async def get_chains():
    async with get_gost_client() as client:
        try:
            r = await client.get("/config/chains")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.get("/hops")
async def get_hops():
    async with get_gost_client() as client:
        try:
            r = await client.get("/config/hops")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.get("/hops/{name}")
async def get_hop(name: str):
    async with get_gost_client() as client:
        try:
            r = await client.get(f"/config/hops/{name}")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise HTTPException(status_code=404, detail="Hop 不存在")
            raise
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")


@router.put("/hops/{name}")
async def update_hop(name: str, data: dict):
    async with get_gost_client() as client:
        try:
            r = await client.put(f"/config/hops/{name}", json=data)
            r.raise_for_status()
            await client.post("/config/reload")
            return {"ok": True}
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"GOST API 连接失败: {str(e)}")
