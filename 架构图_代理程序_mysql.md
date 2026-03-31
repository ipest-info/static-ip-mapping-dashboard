# Static IP Proxy Mapping Dashboard (MySQL)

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
    Backend[Backend FastAPI<br/>端口 8000]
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

## 部署拓扑：办公室 → 云厂商国内 → CEN → 新加坡 ECS → 代理分流

```mermaid
flowchart LR
  subgraph office [办公室]
    PCs["数千台办公PC"]
  end

  subgraph aliyun_cn [云厂商国内 Region]
    ExpressConnect[高速通道<br/>Express Connect]
  end

  subgraph cen [云企业网]
    CEN[CEN<br/>Cloud Enterprise Network]
  end

  subgraph aliyun_sg [云厂商新加坡 Region]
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

  PCs -->|"内网流量-
部分路由到跨境专线"| ExpressConnect
  ExpressConnect --> CEN
  CEN -->|"跨 Region 流量"| ProxySplit
  ProxySplit -->|"按源 IP 分流"| Proxy1
  ProxySplit -->|"按源 IP 分流"| Proxy2
  ProxySplit -->|"按源 IP 分流"| ProxyN
  Proxy1 --> Internet
  Proxy2 --> Internet
  ProxyN --> Internet
```

**说明**：

1. 办公室PC完成跨境的方法可以根据自身条件选择，本例中采用的是办公室与云厂商之间打通高速通道，通过云厂商完成跨境上网的流程
2. 办公室上网过程中，哪些目标网址需要走跨境专线，哪些不走，建议在办公室的路由层面确定，避免绕路；
3. 无论哪种方式解决跨境，都需要将流量路由到代理分流服务器上（可以是一个云服务器），这台服务器将流量按策略分流到不同的代理IP，再由代理IP访问互联网或目标业务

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

**说明：**

1. 根据办公室PC内网IP的Hash值，转发到某个固定的代理节点进行代理上网；
2. 在WebUI管理后台配置办公室PC的内网IP和某个固定的代理节点之间的绑定关系，保证这个PC从指定的代理节点上网；

## 4. 管理面：WebUI 与后端

---

![1774968669054](image/架构图_代理程序_mysql/1774968669054.png)
