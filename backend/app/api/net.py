from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter()


def _first_public_token(header_value: str) -> str | None:
    # X-Forwarded-For 形如: "client, proxy1, proxy2"
    parts = [p.strip() for p in (header_value or "").split(",") if p and p.strip()]
    return parts[0] if parts else None


@router.get("/my-ip")
async def my_ip(request: Request):
    xff = request.headers.get("x-forwarded-for", "")
    xri = request.headers.get("x-real-ip", "")

    ip = _first_public_token(xff) if xff else ""
    source = "x-forwarded-for" if ip else ""

    if not ip and xri:
        ip = xri.strip()
        source = "x-real-ip"

    if not ip:
        ip = (request.client.host if request.client else "") or ""
        source = "remote"

    return {
        "ip": ip,
        "source": source,
        "raw": {
            "x_forwarded_for": xff,
            "x_real_ip": xri,
            "remote": (request.client.host if request.client else None),
        },
    }

