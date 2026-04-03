from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from pydantic import BaseModel

from app.config import settings
from app.database import async_session
from app.crud import (
    get_admin_by_username,
    update_admin_password as crud_update_admin_password,
)
from app.security import verify_password

router = APIRouter()
security = HTTPBearer(auto_error=False)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=ALGORITHM)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=401, detail="未登录")
    try:
        payload = jwt.decode(
            credentials.credentials, settings.secret_key, algorithms=[ALGORITHM]
        )
        username: str = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="无效凭证")
        return username
    except JWTError:
        raise HTTPException(status_code=401, detail="无效凭证")


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest):
    async with async_session() as session:
        admin = await get_admin_by_username(session, req.username)
        if not admin or not verify_password(req.password, admin.password):
            raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_access_token(data={"sub": req.username})
    return LoginResponse(access_token=token)


@router.get("/me")
def me(username: str = Depends(get_current_user)):
    return {"username": username}


@router.post("/change-password")
async def change_password(
    req: ChangePasswordRequest,
    username: str = Depends(get_current_user),
):
    if not req.new_password or len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码长度至少为 6 位")
    async with async_session() as session:
        admin = await get_admin_by_username(session, username)
        if not admin:
            raise HTTPException(status_code=403, detail="无权操作")
        if not verify_password(req.old_password, admin.password):
            raise HTTPException(status_code=400, detail="原密码错误")
        await crud_update_admin_password(session, username, req.new_password)
    return {"message": "密码已修改"}
