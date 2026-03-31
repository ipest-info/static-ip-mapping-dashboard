# 代理程序 WebUI 架构图（MySQL 版）

## 1. 整体架构

```mermaid
flowchart TB
  subgraph admin [管理员]
    Browser[浏览器]
  end

  subgraph gateway [宿主机 / 网关]
    subgraph docker [Docker]
      Frontend[Nginx + Vue 前端<br/>端口 80]
    end
    Backend[Backend FastAPI<br/>Conda gost-webui<br/>端口 8000]
    iptables[iptables<br/>mangle TPROXY]
    ProxyProgram[代理程序<br/>透明代理 12345<br/>PC 覆盖 12346+<br/>API 1081]
    MySQL[(MySQL)]
  end

  subgraph office [办公室]
    PC1[PC A]
    PC2[PC B]
  end

  subgraph proxy_pool [代理池]
    P1[代理1]
    P2[代理2]
    P3[代理N]
  end

  Internet[互联网]

  Browser -->|"http /api"| Frontend
  Frontend -->|"代理 /api"| Backend
  Backend -->|"REST"| ProxyProgram
  Backend --> MySQL

  PC1 -->|"流量"| iptables
  PC2 -->|"流量"| iptables
  iptables -->|"按源 IP 分流"| ProxyProgram
  ProxyProgram --> P1
  ProxyProgram --> P2
  ProxyProgram --> P3
  P1 --> Internet
  P2 --> Internet
  P3 --> Internet
```

---

## 部署拓扑：办公室 → 阿里云国内 → CEN → 新加坡 ECS → 代理分流

```mermaid
flowchart LR
  subgraph office [办公室]
    PCs["约 400 台 PC"]
  end

  subgraph aliyun_cn [阿里云国内 Region]
    ExpressConnect[高速通道<br/>Express Connect]
  end

  subgraph cen [云企业网]
    CEN[CEN<br/>Cloud Enterprise Network]
  end

  subgraph aliyun_sg [阿里云新加坡 Region]
    subgraph ecs [ECS 实例]
      WebUI[WebUI 前端/后端]
      ProxySplit[代理分流服务]
    end
  end

  subgraph proxy_pool [代理 IP 池]
    Proxy1[代理1]
    Proxy2[代理2]
    ProxyN[代理N]
  end

  Internet[互联网 / 目标业务]

  PCs -->|"内网流量"| ExpressConnect
  ExpressConnect --> CEN
  CEN -->|"跨 Region 流量"| ProxySplit
  ProxySplit -->|"按源 IP 分流"| Proxy1
  ProxySplit -->|"按源 IP 分流"| Proxy2
  ProxySplit -->|"按源 IP 分流"| ProxyN
  Proxy1 --> Internet
  Proxy2 --> Internet
  ProxyN --> Internet
```

**说明**：办公室约 400 台 PC 经**高速通道**接入阿里云国内 Region，再经 **CEN** 连通至新加坡 Region。新加坡一台 **ECS** 部署本产品（WebUI + 代理程序 + iptables），将流量按策略**分流到不同代理 IP**，由代理访问互联网或目标业务。

---

## 3. 透明代理数据流（办公室 PC → 外网）

```mermaid
flowchart LR
  subgraph office [办公室]
    PC[办公室 PC]
  end

  subgraph host [宿主机]
    PREROUTING[PREROUTING]
    PROXY_OVERRIDE[PROXY_OVERRIDE<br/>源 IP 匹配?]
    PROXY_CHAIN[代理链<br/>SKIP_NETS / 端口]
    TPROXY_12345[TPROXY 12345<br/>默认 Hash]
    TPROXY_12346[TPROXY 12346+<br/>PC 固定代理]
    ProxyProgram[代理程序]
    chain0[chain-0 多节点]
    chainN[chain-N 单节点]
  end

  subgraph proxies [上游代理]
    Node1[节点1]
    Node2[节点2]
  end

  Internet[互联网]

  PC --> PREROUTING
  PREROUTING --> PROXY_OVERRIDE
  PROXY_OVERRIDE -->|"匹配覆盖"| TPROXY_12346
  PROXY_OVERRIDE -->|"未匹配"| PROXY_CHAIN
  PROXY_CHAIN --> TPROXY_12345
  TPROXY_12345 --> ProxyProgram
  TPROXY_12346 --> ProxyProgram
  ProxyProgram --> chain0
  ProxyProgram --> chainN
  chain0 --> Node1
  chain0 --> Node2
  chainN --> Node1
  Node1 --> Internet
  Node2 --> Internet
```

---

## 4. 管理面：WebUI 与后端

```mermaid
flowchart TB
  Admin[管理员]
  Browser[浏览器]
  Frontend[前端 Docker :80]
  Backend[后端 :8000]
  Proxy_API[代理程序 API :1081]
  DB[(MySQL)]
  Proxy_Config[代理程序配置<br/>chains / hops / services]

  Admin --> Browser
  Browser -->|"访问 /"| Frontend
  Browser -->|"API /api/*"| Frontend
  Frontend -->|"代理请求"| Backend
  Backend --> DB
  Backend -->|"GET/POST 配置"| Proxy_API
  Proxy_API --> Proxy_Config
```

---

## 5. 组件与端口一览

| 组件       | 运行方式           | 端口                                           | 说明                                |
| ---------- | ------------------ | ---------------------------------------------- | ----------------------------------- |
| 前端       | Docker             | 80                                             | Nginx + Vue，代理 /api 到后端       |
| 后端       | Conda (gost-webui) | 8000                                           | FastAPI，MySQL，调用 代理程序 API   |
| 代理程序   | 宿主机进程         | 12345（默认）、12346+（PC 覆盖）、1081（API） | 透明代理 + 配置 API                 |
| iptables   | 宿主机             | -                                              | mangle 表 TPROXY 到 12345/12346+    |

