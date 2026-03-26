"""SQLite 数据库"""
import os
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, text
from sqlalchemy.sql import func

DB_PATH = os.getenv("DATABASE_PATH", "./data/gost_webui.db")
os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
DATABASE_URL = f"sqlite+aiosqlite:///{os.path.abspath(DB_PATH)}"


class Base(DeclarativeBase):
    pass


class ProxyNode(Base):
    __tablename__ = "proxy_nodes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    host = Column(String(255), nullable=False)
    port = Column(Integer, nullable=False)
    protocol = Column(String(20), default="http")
    username = Column(String(255), default="")
    password = Column(String(255), default="")
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
    expires_at = Column(DateTime, nullable=True)
    status = Column(String(20), default="active")  # active | paused
    last_check_at = Column(DateTime, nullable=True)
    last_ok = Column(Integer, nullable=True)  # 1 ok, 0 fail
    last_latency_ms = Column(Integer, nullable=True)
    last_error = Column(String(2000), nullable=True)


class PcIp(Base):
    __tablename__ = "pc_ips"
    id = Column(Integer, primary_key=True, autoincrement=True)
    ip_or_range = Column(String(64), nullable=False, unique=True)  # 192.168.1.100 or 192.168.1.0/24
    remark = Column(String(255), default="")
    created_at = Column(DateTime, server_default=func.now())


class MappingOverride(Base):
    __tablename__ = "mapping_overrides"
    id = Column(Integer, primary_key=True, autoincrement=True)
    pc_ip_id = Column(Integer, ForeignKey("pc_ips.id"), nullable=False)
    proxy_node_id = Column(Integer, ForeignKey("proxy_nodes.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class AdminUser(Base):
    __tablename__ = "admin_users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(64), nullable=False, unique=True)
    password = Column(String(255), nullable=False)


engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    from app.config import settings

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # 兼容旧库：若无 expires_at 则添加
        try:
            await conn.execute(text("ALTER TABLE proxy_nodes ADD COLUMN expires_at DATETIME"))
        except Exception:
            pass
        try:
            await conn.execute(text("ALTER TABLE proxy_nodes ADD COLUMN status VARCHAR(20) DEFAULT 'active'"))
        except Exception:
            pass
        try:
            await conn.execute(text("ALTER TABLE proxy_nodes ADD COLUMN last_check_at DATETIME"))
        except Exception:
            pass
        try:
            await conn.execute(text("ALTER TABLE proxy_nodes ADD COLUMN last_ok INTEGER"))
        except Exception:
            pass
        try:
            await conn.execute(text("ALTER TABLE proxy_nodes ADD COLUMN last_latency_ms INTEGER"))
        except Exception:
            pass
        try:
            await conn.execute(text("ALTER TABLE proxy_nodes ADD COLUMN last_error VARCHAR(2000)"))
        except Exception:
            pass

    # 若不存在管理员则从环境变量初始化
    async with async_session() as session:
        r = await session.execute(select(AdminUser).limit(1))
        if r.scalar_one_or_none() is None:
            admin = AdminUser(
                username=settings.admin_user,
                password=settings.admin_password,
            )
            session.add(admin)
            await session.commit()
