"""MySQL 数据库（SQLAlchemy asyncio + asyncmy）"""
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.engine.url import make_url

from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
)


class Base(DeclarativeBase):
    pass


class ProxyNode(Base):
    __tablename__ = "proxy_nodes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    host = Column(String(255), nullable=False)
    # 代理 IP 所在地区（用于展示/筛选，不影响 GOST 同步）
    region = Column(String(255), nullable=False, default="")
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


async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    from app.security import hash_password  # 延迟导入：安全模块不依赖 CRUD/DB，避免耦合
    url = make_url(settings.database_url)
    schema = url.database
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        # 兼容旧库：确保 proxy_nodes 增加 region 列（避免部署/导入失败）
        if schema:
            r = await conn.execute(
                text(
                    """
                    SELECT 1
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA=:schema
                      AND TABLE_NAME='proxy_nodes'
                      AND COLUMN_NAME='region'
                    LIMIT 1
                    """
                ),
                {"schema": schema},
            )
            exists = r.first() is not None
            if not exists:
                await conn.execute(
                    text(
                        "ALTER TABLE proxy_nodes ADD COLUMN region VARCHAR(255) NOT NULL DEFAULT ''"
                    )
                )

    async with async_session() as session:
        r = await session.execute(select(AdminUser).limit(1))
        admin = r.scalar_one_or_none()
        if admin is None:
            # 新建默认管理员（密码 hash）
            admin = AdminUser(
                username=settings.admin_user,
                password=hash_password(settings.admin_password),
            )
            session.add(admin)
            await session.commit()
        else:
            # 兼容迁移：若已有用户密码为明文（不以 $2b$ 开头），自动 hash 更新
            if not admin.password.startswith("$2b$"):
                admin.password = hash_password(admin.password)
                await session.commit()



