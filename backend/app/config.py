from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # mysql+asyncmy://user:pass@127.0.0.1:3306/dbname?charset=utf8mb4
    database_url: str = "mysql+asyncmy://gost:gostdev@127.0.0.1:3306/gost_webui?charset=utf8mb4"

    gost_api_url: str = "http://127.0.0.1:1081"
    gost_api_user: str = "user"
    gost_api_pass: str = "pass"
    # 同步后保存配置到文件的路径（相对后端进程 cwd 或绝对路径；Docker 下可挂载目录并设如 /app/config/gost.yml）
    gost_config_save_path: str = "./config/gost.yml"
    # PC-代理覆盖：是否在「应用 iptables 覆盖」时由 Python 自动执行生成的脚本（需 root/sudo）
    iptables_override_auto_apply: bool = True
    # 生成的 iptables 覆盖脚本保存路径（仅生成并保存；当 auto_apply 为 True 时会执行该脚本）
    iptables_override_script_path: str = "./scripts/iptables-overrides-generated.sh"
    # True：本机进程发起的 TCP 也经 OUTPUT/GOST_LOCAL 走透明代理；False：仅转发流量（PREROUTING）走透明代理，宿主机直连外网（含访问代理池 IP）不被劫持
    iptables_local_output_tproxy: bool = False
    secret_key: str = "change-me-in-production"
    admin_user: str = "admin"
    admin_password: str = "admin123"

    # 代理健康检查
    proxy_health_enabled: bool = True
    proxy_health_interval_seconds: int = 60
    proxy_health_timeout_seconds: int = 5
    proxy_health_concurrency: int = 20
    proxy_health_probe_url: str = "https://api.ipify.org?format=json"

    class Config:
        env_file = ".env"


settings = Settings()
