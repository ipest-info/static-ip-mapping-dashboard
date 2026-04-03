-- MySQL 初始化建表脚本（建议在空库/新库上执行）
-- 与后端 SQLAlchemy model 对齐：
--  - proxy_nodes: 新增 region 字段
--  - pc_ips / mapping_overrides / admin_users 表
--
-- 用法示例：
--   USE gost_webui;
--   SOURCE docs/init_db.sql;
-- 或
--   mysql -u <user> -p <db> < docs/init_db.sql

SET NAMES utf8mb4;

-- 代理池：proxy_nodes
CREATE TABLE IF NOT EXISTS proxy_nodes (
  id INT AUTO_INCREMENT PRIMARY KEY,
  host VARCHAR(255) NOT NULL,
  region VARCHAR(255) NOT NULL DEFAULT '',
  port INT NOT NULL,
  protocol VARCHAR(20) DEFAULT 'http',
  username VARCHAR(255) DEFAULT '',
  password VARCHAR(255) DEFAULT '',
  sort_order INT DEFAULT 0,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  expires_at DATETIME NULL,
  status VARCHAR(20) DEFAULT 'active', -- active | paused
  last_check_at DATETIME NULL,
  last_ok INT NULL, -- 1 ok, 0 fail
  last_latency_ms INT NULL,
  last_error VARCHAR(2000) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- PC-代理覆盖：pc_ips
CREATE TABLE IF NOT EXISTS pc_ips (
  id INT AUTO_INCREMENT PRIMARY KEY,
  ip_or_range VARCHAR(64) NOT NULL UNIQUE, -- 192.168.1.100 或 192.168.1.0/24
  remark VARCHAR(255) DEFAULT '',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- PC-代理覆盖关系：mapping_overrides
CREATE TABLE IF NOT EXISTS mapping_overrides (
  id INT AUTO_INCREMENT PRIMARY KEY,
  pc_ip_id INT NOT NULL,
  proxy_node_id INT NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_mapping_overrides_pc_ip
    FOREIGN KEY (pc_ip_id) REFERENCES pc_ips(id),
  CONSTRAINT fk_mapping_overrides_proxy_node
    FOREIGN KEY (proxy_node_id) REFERENCES proxy_nodes(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 后台管理员：admin_users
CREATE TABLE IF NOT EXISTS admin_users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(64) NOT NULL UNIQUE,
  password VARCHAR(255) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

