# 第 8 章 · Nginx

> **一句话结论**：Nginx 是**「事件驱动 + 多进程 + 异步非阻塞」**的 HTTP 服务器与反向代理。它的核心价值是**用极少的资源扛住极高的并发**（一台 4 核机器可以撑 10 万并发连接），代价是**配置的每一行都有语义，且很多默认值是「陷阱」**。
> **核心矛盾**：**Nginx 位于「流量的最外层」——它的任何一个配置错误，都会被放大成全站故障**。`proxy_read_timeout` 设短了 → 全站 504；`worker_connections` 设小了 → 全站连接被拒；`keepalive` 没配 → 后端端口耗尽。
> **学完的标准**：能独立写出一份生产级 `nginx.conf`（含 upstream 健康检查、超时、限流、gzip、缓存、日志），并能根据「502 / 504 / 499」快速定位是**哪一层**出的问题。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. HTTP 请求/响应报文结构 | 第 9 卷第 1 章 |
| 2. TCP 三次握手与 TIME_WAIT | [专题 B 第 2 章](../专题B-SQL与计算机基础/02-计算机网络.md) |
| 3. 什么是反向代理 | —— |
| 4. 负载均衡的常见算法 | —— |
| 5. 什么是「惊群」 | —— |
| 6. 限流的常见算法（令牌桶/漏桶） | 第 9 卷第 14 章 |
| 7. Docker 网络与端口映射 | **本卷第 9 章** |

**特别提醒**：**第 2 题是排查「后端端口耗尽」的地基**。Nginx 到后端默认用短连接，**每个请求都新建 TCP 连接 → TIME_WAIT 堆积 → 端口耗尽 → 502**。

---

## 1. 它解决什么问题

### 1.1 Nginx 在架构中的位置

```
用户
  ↓ HTTPS (443)
CDN / WAF（可选）
  ↓
┌─────────────────────────────────┐
│  Nginx（第一层）                 │
│  · TLS 终止（卸载 HTTPS）        │
│  · 静态资源（JS/CSS/图片）        │
│  · 反向代理 + 负载均衡            │
│  · 限流 / 黑白名单 / 跨域         │
│  · gzip / 缓存                    │
└─────────────────────────────────┘
  ↓ HTTP (8080)
┌─────────────────────────────────┐
│  应用集群（Tomcat / Spring Boot）│
│  · 业务逻辑                       │
│  · 动态渲染                       │
└─────────────────────────────────┘
  ↓
MySQL / Redis / MQ
```

### 1.2 为什么需要 Nginx（而不是让 Tomcat 直接对外）

| 能力 | Tomcat | Nginx |
|---|---|---|
| **并发模型** | 一请求一线程（BIO/NIO 混合） | **事件驱动（epoll）**，单进程可处理万级连接 |
| **静态资源** | 弱（走 Servlet） | **强（sendfile 零拷贝）** |
| **TLS 终止** | 支持但性能差 | **强**（硬件加速、session 复用） |
| **负载均衡** | 无 | **内置多种算法 + 健康检查** |
| **限流/熔断** | 无 | **`limit_req` / `limit_conn`** |
| **平滑重启** | 需重启 | **`nginx -s reload` 零中断** |
| **资源占用** | 高（每连接一线程） | **极低**（每连接几十字节） |

**一句话**：**Tomcat 擅长「执行业务」，Nginx 擅长「管理连接」**。让专业的人干专业的事。

### 1.3 本章要解决的问题

| # | 问题 |
|---|---|
| 1 | Nginx 为什么快？`master` + `worker` 是怎么协作的？ |
| 2 | `worker_connections` 和 `worker_processes` 怎么配？ |
| 3 | `location` 的匹配优先级到底是什么顺序？ |
| 4 | `proxy_pass` 带不带 `/` 有什么区别？（高频坑） |
| 5 | 负载均衡的 5 种算法怎么选？ |
| 6 | 怎么配健康检查？`max_fails` 和 `fail_timeout` 是什么？ |
| 7 | 502 / 504 / 499 分别是谁的问题？ |
| 8 | 怎么配限流？`burst` 和 `nodelay` 是什么？ |
| 9 | 为什么后端端口会被耗尽？`keepalive` 怎么配？ |
| 10 | 怎么配 gzip 和静态资源缓存？ |
| 11 | 怎么让 Nginx 传递真实客户端 IP？ |

---

## 2. 核心原理

### 2.1 进程模型：master + worker

```
         ┌──────────────┐
         │  master 进程  │  ← root 启动，只做「管理」
         │  （1 个）     │     读配置、启停 worker、平滑 reload
         └──────┬───────┘
      ┌─────────┼─────────┐
      ↓         ↓         ↓
  ┌────────┐┌────────┐┌────────┐
  │worker 1││worker 2││worker 3│  ← 实际处理请求
  │（nobody）│（nobody）│（nobody）│     每个 worker 独立、单线程
  └────────┘└────────┘└────────┘
      ↓         ↓         ↓
   epoll 事件循环（每个 worker 一个）
```

**关键设计**：

| 设计 | 好处 |
|---|---|
| **master 只做管理** | 权限分离（master 是 root，worker 是 nobody） |
| **worker 之间独立** | 一个 worker 崩溃不影响其他（无共享状态） |
| **每个 worker 单线程 + epoll** | **无锁、无上下文切换**，性能极高 |
| **worker 数 = CPU 核数** | 每个核一个 worker，无竞争 |

```nginx
worker_processes auto;              # 自动 = CPU 核数
worker_cpu_affinity auto;           # 绑定 CPU（减少缓存失效）
worker_rlimit_nofile 65535;         # 每个 worker 可打开的文件数
```

**平滑 reload 的原理**：

```
① master 收到 HUP 信号
② master 读新配置，启动新的 worker（用新配置）
③ master 向旧 worker 发送「优雅退出」信号
④ 旧 worker 处理完「当前请求」后退出（不再接新请求）
    ↓
整个过程「零中断」
```

**⚠️ `reload` 不是「零成本」**：**旧 worker 要等在途请求处理完**。如果请求很慢（如长轮询），旧 worker 会长期存在 → **内存翻倍**。

### 2.2 为什么快：epoll + 异步非阻塞

```
传统模型（Apache prefork / Tomcat BIO）：
  一个连接 → 一个进程/线程
  1 万连接 → 1 万个线程 → 每个线程 1MB 栈 → 10GB 内存
  且线程切换开销巨大

Nginx（epoll）：
  一个 worker → 一个事件循环 → 管理 N 个连接
  1 万连接 → 1 个 worker（几 MB 内存）
  事件驱动：只有「有数据可读/可写」时才处理
```

**epoll 的核心优势**：**O(1) 就绪通知**（不用遍历所有连接），而 `select`/`poll` 是 O(N)。

**异步非阻塞的含义**：

```
worker 收到请求 → 转发给后端 → 不等待 → 继续处理其他请求
                              ↓
                后端返回 → epoll 通知 → worker 处理响应
```

**这就是为什么 Nginx 能用「几个进程」扛住「十万并发」**。

### 2.3 `worker_connections` 怎么算

```nginx
events {
    worker_connections 10240;      # 每个 worker 的最大连接数
    use epoll;
    multi_accept on;               # 一次 accept 多个连接
}
```

**总并发上限 = `worker_processes` × `worker_connections`**。

**⚠️ 关键细节**：**每个「代理请求」消耗 2 个连接**（1 个客户端 + 1 个后端）。

```
worker_connections = 10240
  → 理论最大并发连接 10240
  → 若全是反向代理 → 实际只能处理 5120 个并发请求
```

**还要考虑 `worker_rlimit_nofile`**：

```nginx
worker_rlimit_nofile 65535;    # 必须 >= worker_connections × 2
```

**否则**：**连接数受限于文件描述符上限，`worker_connections` 设再大也没用**。

**验证**：

```bash
# 查看实际使用的 fd 数
ls /proc/$(pgrep -f "nginx: worker" | head -1)/fd | wc -l

# 查看 nginx 报错
grep "too many open files" /var/log/nginx/error.log
```

### 2.4 `location` 匹配优先级

**这是 Nginx 最容易搞错的地方**。优先级从高到低：

```
① = /exact          精确匹配（最高）
② ^~ /prefix/       前缀匹配（匹配后停止搜索正则）
③ ~ / ~*            正则匹配（按配置顺序，第一个匹配的生效）
④ /prefix/          普通前缀匹配（最长匹配）
⑤ /                 通用匹配（最低）
```

**记忆口诀**：**「精确 > 前缀阻断 > 正则 > 普通前缀 > 通用」**。

**示例**：

```nginx
server {
    location = /api/health { return 200 "ok"; }        # ① 精确
    location ^~ /static/   { root /data; }             # ② 前缀阻断（不走正则）
    location ~ \.php$      { fastcgi_pass ...; }       # ③ 正则
    location /api/         { proxy_pass http://api; }  # ④ 普通前缀
    location /             { root /usr/share/nginx/html; }  # ⑤ 通用
}
```

| 请求 | 匹配结果 | 原因 |
|---|---|---|
| `/api/health` | ① | 精确匹配 |
| `/static/a.png` | ② | `^~` 命中后**不再检查正则** |
| `/index.php` | ③ | 正则匹配 |
| `/api/user` | ④ | 前缀匹配 |
| `/foo` | ⑤ | 通用 |

**⚠️ 最容易错的点**：**`^~` 和 `~` 的顺序**。

```nginx
location ~ \.png$ { ... }      # 正则
location ^~ /images/ { ... }   # 前缀阻断

# 请求 /images/a.png
# → ^~ 优先（即使正则在配置里更靠前）
```

**因为 `^~` 的优先级高于正则**。**但注意**：**普通前缀（`/prefix/`）的优先级低于正则**。

```nginx
location /images/ { ... }      # 普通前缀
location ~ \.png$ { ... }      # 正则

# 请求 /images/a.png → 命中正则！（因为正则优先于普通前缀）
```

**这是很多人踩过的坑**：**以为「前缀越长越优先」，实际上「正则优先于普通前缀」**。

**`location` 匹配的完整流程**（Nginx 源码逻辑）：

```
① 先找「精确匹配 =」→ 命中则立即返回
② 再找「最长普通前缀匹配」→ 记住它
③ 若最长前缀是 ^~ → 直接用它，不再看正则
④ 否则按配置顺序试所有正则 → 第一个命中则用它
⑤ 正则都没命中 → 用第 ② 步记住的最长前缀
```

### 2.5 `proxy_pass` 带不带 `/` 的区别

**这是 Nginx 最高频的配置坑**。

```nginx
# 情况 A：不带 URI
location /api/ {
    proxy_pass http://backend;
}
# 请求 /api/user/1 → 转发到 http://backend/api/user/1   （路径原样保留）

# 情况 B：带 URI（有 /）
location /api/ {
    proxy_pass http://backend/;
}
# 请求 /api/user/1 → 转发到 http://backend/user/1       （/api/ 被替换成 /）
```

**规则**：

| `proxy_pass` 写法 | 转发结果 |
|---|---|
| `http://backend` | **原样保留**完整路径（含 `location` 前缀） |
| `http://backend/` | **去掉 `location` 前缀**，替换为 `/` |
| `http://backend/v1/` | **去掉 `location` 前缀**，替换为 `/v1/` |

**记忆**：**`proxy_pass` 里只要「有路径」（哪怕只是一个 `/`），就会「替换」`location` 匹配到的部分**。

**⚠️ 与正则 `location` 一起用的坑**：

```nginx
location ~ ^/api/(.*)$ {
    proxy_pass http://backend/$1;    # ✅ 正则捕获，必须显式写路径
    # proxy_pass http://backend;     # ❌ 正则 location 里不能不带 URI
}
```

**正则 `location` 中，`proxy_pass` 必须带 URI**，否则报错：

```
nginx: [emerg] "proxy_pass" cannot have URI part in location given by regular expression
```

### 2.6 负载均衡算法

```nginx
upstream backend {
    # ① 轮询（默认）
    server 10.0.0.1:8080;
    server 10.0.0.2:8080;
}
```

| 算法 | 配置 | 适用 |
|---|---|---|
| **轮询（round-robin）** | 默认 | 后端性能一致 |
| **加权轮询** | `server ... weight=3;` | 后端配置不同 |
| **IP 哈希** | `ip_hash;` | **需要会话保持**（同一 IP 固定后端） |
| **最少连接** | `least_conn;` | **请求耗时差异大** |
| **一致性哈希** | `hash $request_uri consistent;` | **缓存命中率**（同一 URL 固定后端） |
| **随机 + 双选** | `random two least_conn;` | 大规模集群（1.15.1+） |

**加权轮询的「平滑」特性**：

```nginx
upstream backend {
    server 10.0.0.1 weight=3;
    server 10.0.0.2 weight=1;
}
# 实际分配顺序：1 1 2 1 1 1 2 1 ...（平滑，不是 1 1 1 2）
```

**Nginx 的 `smooth weighted round-robin`** 会打散高权重服务器的请求，**避免「连续打同一台」**。

**`ip_hash` 的坑**：

```
① 后端增减 → 大量 IP 重新映射 → 会话丢失
② 用户走代理/VPN → IP 相同 → 全部打到一台
③ 移动网络切换 → IP 变化 → 会话丢失
```

**更好的方案**：**会话存 Redis**（第 9 卷第 13 章），**不用 `ip_hash`**。

**一致性哈希的价值**：

```
后端 3 台 → 加 1 台变成 4 台
  普通 hash：~75% 的 key 重新映射 → 缓存全部失效
  一致性哈希：~25% 的 key 重新映射 → 缓存大部分保留
```

### 2.7 健康检查

**Nginx 开源版只有「被动健康检查」**（`max_fails` + `fail_timeout`）；**主动健康检查需要 Nginx Plus 或 `nginx_upstream_check_module`**。

```nginx
upstream backend {
    server 10.0.0.1:8080 max_fails=3 fail_timeout=30s;
    server 10.0.0.2:8080 max_fails=3 fail_timeout=30s;
    server 10.0.0.3:8080 backup;        # 备用（其他都挂了才用）
    server 10.0.0.4:8080 down;          # 手动下线
}
```

| 参数 | 含义 |
|---|---|
| `max_fails=3` | **30 秒内失败 3 次** → 标记为「不可用」 |
| `fail_timeout=30s` | ① 统计失败的时间窗口；② **标记不可用后，等 30 秒再试一次** |
| `backup` | 备用机（主集群全挂才启用） |
| `down` | 手动标记下线（灰度/维护） |

**⚠️ `max_fails` 的坑**：

```
只配 max_fails 不配 fail_timeout → 默认 10 秒
    ↓
后端「偶发 3 次超时」→ 被摘除 10 秒 → 流量打到其他机器 → 其他机器过载
    ↓
连锁反应：全部被摘除 → 502
```

**建议**：**`max_fails` 不要太小（≥ 3），`fail_timeout` 不要太短（≥ 10s）**，且**配合主动健康检查**。

**主动健康检查（`nginx_upstream_check_module`）**：

```nginx
upstream backend {
    server 10.0.0.1:8080;
    server 10.0.0.2:8080;
    check interval=3000 rise=2 fall=3 timeout=1000 type=http;
    check_http_send "GET /actuator/health HTTP/1.0\r\n\r\n";
    check_http_expect_alive http_2xx http_3xx;
}
```

**`interval=3000`**：每 3 秒主动探测一次。**比被动检查「早发现」**（被动要等真实请求失败）。

### 2.8 超时配置：最重要的三行

```nginx
location /api/ {
    proxy_pass http://backend;

    proxy_connect_timeout 5s;      # 与后端建立 TCP 连接的超时
    proxy_send_timeout    60s;     # 向后端「发送请求」的超时
    proxy_read_timeout    60s;     # 等待后端「响应」的超时（最关键）
}
```

| 参数 | 含义 | 常见坑 |
|---|---|---|
| `proxy_connect_timeout` | TCP 握手超时 | 设太短 → 后端稍慢就 502 |
| `proxy_send_timeout` | 发送请求体超时 | 大文件上传时设太短 → 502 |
| **`proxy_read_timeout`** | **等响应超时** | **设太短 → 慢接口 504**；设太长 → 后端挂了也要等很久 |

**⚠️ 默认值**：**`proxy_read_timeout` 默认 60 秒**。

```
后端有个接口要跑 90 秒（如导出报表）
    ↓
Nginx 60 秒就断开 → 504 Gateway Timeout
    ↓
但后端其实还在跑 → 白跑 + 用户看到错误
```

**修复**：**针对慢接口单独配**。

```nginx
location /api/report/export {
    proxy_pass http://backend;
    proxy_read_timeout 300s;        # 单独放长
}
```

**⚠️ 另一个坑**：**`proxy_read_timeout` 是「两次读之间的间隔」，不是「总时长」**。

```
后端每 30 秒发一个心跳，总共发 10 分钟
    ↓
proxy_read_timeout = 60s → 不会超时（每次间隔 30s < 60s）
```

**这点很重要**：**长轮询 / SSE / WebSocket 场景，只要有心跳，就不会超时**。

### 2.9 502 / 504 / 499 的归因

| 状态码 | 含义 | 谁的问题 | 常见原因 |
|---|---|---|---|
| **502 Bad Gateway** | Nginx 从后端收到「无效响应」或「连不上」 | **后端** | 后端进程挂了 / 端口没监听 / 后端返回非法响应 / **连接被 RST** |
| **504 Gateway Timeout** | Nginx 等后端响应**超时** | **后端太慢** | 慢 SQL / 死锁 / GC 停顿 / 线程池打满 |
| **499 Client Closed Request** | **客户端主动断开**（Nginx 自定义） | **客户端 / 后端太慢** | 用户关页面 / 客户端超时时间 < 后端响应时间 |
| **500** | 后端返回了 500 | 后端业务 | 业务异常 |
| **503 Service Unavailable** | Nginx 主动拒绝 | **Nginx 自身** | `limit_req` 限流 / 上游全挂 / `worker_connections` 打满 |

**排查顺序**：

```
① 看 Nginx error.log（最直接）
   - "connect() failed (111: Connection refused)" → 后端没监听 → 502
   - "upstream timed out" → 后端太慢 → 504
   - "no live upstreams" → 所有后端被摘除 → 502
   - "worker_connections are not enough" → 连接数不够 → 503
② 看 access.log 的 $upstream_status 和 $upstream_response_time
③ 看后端日志（有没有收到请求？）
```

**`499` 的深层原因**：

```
客户端超时 10 秒 → 断开
后端 15 秒才返回
    ↓
Nginx 记录 499（客户端已断开）
    ↓
但后端「白白执行了 15 秒」
```

**修复**：**让后端「感知到客户端断开」并停止执行**（Servlet 3.0 的 `AsyncContext` + `onTimeout`，或定期检查 `response.isCommitted()`）。

### 2.10 限流

```nginx
# 定义限流区（http 块）
limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;
limit_conn_zone $binary_remote_addr zone=conn_limit:10m;

server {
    location /api/ {
        # 请求速率限制
        limit_req zone=api_limit burst=20 nodelay;
        limit_req_status 429;

        # 并发连接限制
        limit_conn conn_limit 10;
        limit_conn_status 429;
    }
}
```

| 参数 | 含义 |
|---|---|
| `rate=10r/s` | **平均每秒 10 个请求**（漏桶速率） |
| `burst=20` | **允许突发 20 个**（桶容量） |
| `nodelay` | **突发请求立即处理**（不排队） |
| `zone=api_limit:10m` | 共享内存 10MB（约存 16 万个 IP 的状态） |

**`burst` 和 `nodelay` 的组合效果**：

| 配置 | 效果 |
|---|---|
| `rate=10r/s` | 超过 10r/s **直接拒绝**（429） |
| `rate=10r/s burst=20` | 超过 10r/s 的**排队**（延迟处理），队列满才拒绝 |
| `rate=10r/s burst=20 nodelay` | 突发 20 个**立即处理**，超过才拒绝（**推荐**） |

**⚠️ 不加 `nodelay` 的问题**：

```
rate=10r/s burst=20
第 11 个请求 → 排队，延迟 100ms 处理
第 31 个请求 → 队列满 → 拒绝
    ↓
用户感知：前 20 个「慢慢返回」，体验差
```

**⚠️ `$binary_remote_addr` vs `$remote_addr`**：

```
$remote_addr         → 字符串（"192.168.1.1"，15 字节）
$binary_remote_addr  → 二进制（4 字节，IPv4）
    ↓
同样的 10MB 内存：$remote_addr 存 6.4 万个，$binary_remote_addr 存 16 万个
```

**必须用 `$binary_remote_addr`**。

**⚠️ 集群限流的问题**：**Nginx 的 `limit_req` 是「单实例」的**。3 台 Nginx → 实际限流是 `3 × rate`。

**修复**：用 **Redis + Lua 做分布式限流**（第 9 卷第 14 章），或用 **OpenResty 的 `lua-resty-limit-traffic`**（共享字典 + 集群同步）。

### 2.11 后端长连接（keepalive）

**默认行为**：**Nginx 到后端用「短连接」**（每个请求新建 TCP）。

```
1000 QPS → 每秒 1000 次 TCP 握手 + 挥手
    ↓
后端机器 TIME_WAIT 堆积（默认 60 秒）→ 6 万个 TIME_WAIT
    ↓
端口耗尽（可用端口约 2.8 万）→ 无法建立新连接 → 502
```

**修复**：

```nginx
upstream backend {
    server 10.0.0.1:8080;
    server 10.0.0.2:8080;
    keepalive 64;                    # 每个 worker 保持 64 个空闲长连接
    keepalive_requests 1000;         # 每个连接最多处理 1000 个请求
    keepalive_timeout 60s;           # 空闲 60 秒后关闭
}

location /api/ {
    proxy_pass http://backend;
    proxy_http_version 1.1;                       # 必须 1.1（1.0 不支持 keepalive）
    proxy_set_header Connection "";               # 必须清空（否则发 close）
}
```

**⚠️ 三行缺一不可**：

```nginx
proxy_http_version 1.1;
proxy_set_header Connection "";
upstream { keepalive 64; }
```

**只配 `keepalive 64` 而不配前两行 → 完全不生效**（这是最常见的坑）。

**`keepalive` 数值怎么定**：

```
keepalive ≈ 后端 QPS × 平均响应时间(秒)
例：后端 1000 QPS，平均响应 50ms → 1000 × 0.05 = 50 → 设 64
```

### 2.12 真实客户端 IP

**问题**：**经过 Nginx 后，后端看到的 `remoteAddr` 是 Nginx 的 IP**。

```nginx
location /api/ {
    proxy_pass http://backend;
    proxy_set_header Host              $host;
    proxy_set_header X-Real-IP         $remote_addr;
    proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

| Header | 含义 |
|---|---|
| `X-Real-IP` | **直接上游的 IP**（单值） |
| `X-Forwarded-For` | **IP 链**（`客户端, 代理1, 代理2`） |
| `X-Forwarded-Proto` | 原始协议（`http` / `https`） |

**`$proxy_add_x_forwarded_for`** = `$http_x_forwarded_for + ", " + $remote_addr`（**追加，不覆盖**）。

**Spring Boot 侧**：

```yaml
server:
  forward-headers-strategy: framework    # 让 Spring 使用 X-Forwarded-*
  tomcat:
    remoteip:
      remote-ip-header: X-Forwarded-For
      protocol-header: X-Forwarded-Proto
```

```java
// 或手动获取
String clientIp = request.getHeader("X-Forwarded-For");
// ⚠️ 要取第一个（最左边是客户端），且要防伪造
if (clientIp != null) {
    clientIp = clientIp.split(",")[0].trim();
}
```

**⚠️ 安全警告**：**`X-Forwarded-For` 可以被客户端伪造**。

```
攻击者直接访问：
  GET /api HTTP/1.1
  X-Forwarded-For: 1.1.1.1

Nginx 追加后：X-Forwarded-For: 1.1.1.1, <真实IP>
    ↓
如果后端取「第一个」→ 拿到伪造的 1.1.1.1
```

**正确做法**：

- **只信任「已知代理」的追加**：用 `realip` 模块
- **取「倒数第 N 个」**（N = 可信代理层数），而不是第一个

```nginx
# 只信任来自 10.0.0.0/8 的 X-Forwarded-For
set_real_ip_from 10.0.0.0/8;
real_ip_header X-Forwarded-For;
real_ip_recursive on;
```

### 2.13 gzip 与静态资源缓存

```nginx
# gzip（http 块）
gzip on;
gzip_vary on;                       # 加 Vary: Accept-Encoding
gzip_comp_level 6;                  # 1~9，6 是性价比最高的
gzip_min_length 1024;               # 小于 1KB 不压缩（压缩后可能更大）
gzip_types text/plain text/css application/json application/javascript
           application/xml image/svg+xml;
gzip_disable "msie6";               # 老 IE 有 bug

# 静态资源缓存
location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff2?)$ {
    root /data/static;
    expires 30d;
    add_header Cache-Control "public, immutable";
    access_log off;
}
```

**⚠️ `gzip_types` 的坑**：**默认只压缩 `text/html`**。**JSON / JS / CSS 必须显式加上**。

**⚠️ 不要压缩图片**：**JPEG/PNG 已经是压缩格式，再 gzip 反而变大 + 浪费 CPU**。

**`expires 30d` 的配套**：**文件名带 hash**（`app.a1b2c3.js`），这样「内容变 → 文件名变 → 缓存自动失效」。

**`immutable` 的作用**：**告诉浏览器「这个文件永远不会变，不用发条件请求」** → **省掉 304 的往返**。

### 2.14 HTTPS 配置

```nginx
server {
    listen 443 ssl http2;
    server_name example.com;

    ssl_certificate     /etc/nginx/ssl/example.com.pem;
    ssl_certificate_key /etc/nginx/ssl/example.com.key;

    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;

    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 1d;
    ssl_session_tickets off;

    add_header Strict-Transport-Security "max-age=31536000" always;
}

# HTTP 跳转 HTTPS
server {
    listen 80;
    server_name example.com;
    return 301 https://$host$request_uri;
}
```

**关键点**：

| 配置 | 作用 |
|---|---|
| `http2` | 多路复用（一个连接并发多个请求） |
| `TLSv1.3` | 1-RTT 握手（甚至 0-RTT） |
| `ssl_session_cache` | **会话复用**（避免每次完整握手） |
| `ssl_session_tickets off` | **关闭 ticket**（有前向安全性争议） |
| **`Strict-Transport-Security`** | 强制浏览器后续用 HTTPS |

**⚠️ `http2` 的坑**：**`listen 443 ssl http2;` 是旧写法**。**Nginx 1.25.1+ 推荐**：

```nginx
listen 443 ssl;
http2 on;
```

---

## 3. 正确用法

### 3.1 生产级 `nginx.conf` 完整模板

```nginx
user  nginx;
worker_processes  auto;
worker_rlimit_nofile 65535;

error_log  /var/log/nginx/error.log warn;
pid        /var/run/nginx.pid;

events {
    use epoll;
    worker_connections  10240;
    multi_accept on;
}

http {
    include       /etc/nginx/mime.types;
    default_type  application/octet-stream;

    # ── 日志格式（含 upstream 耗时，排查必备）──
    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent" "$http_x_forwarded_for" '
                    'rt=$request_time uct=$upstream_connect_time '
                    'uht=$upstream_header_time urt=$upstream_response_time';
    access_log /var/log/nginx/access.log main;

    # ── 基础优化 ──
    sendfile        on;
    tcp_nopush      on;
    tcp_nodelay     on;
    keepalive_timeout  65;
    client_max_body_size 20m;
    client_body_buffer_size 128k;
    server_tokens   off;

    # ── gzip ──
    gzip on;
    gzip_vary on;
    gzip_comp_level 6;
    gzip_min_length 1024;
    gzip_types text/plain text/css application/json application/javascript
               application/xml image/svg+xml;

    # ── 限流区 ──
    limit_req_zone  $binary_remote_addr zone=api_limit:10m rate=50r/s;
    limit_conn_zone $binary_remote_addr zone=conn_limit:10m;

    # ── 上游 ──
    upstream app_backend {
        least_conn;
        server 10.0.0.1:8080 max_fails=3 fail_timeout=15s;
        server 10.0.0.2:8080 max_fails=3 fail_timeout=15s;
        server 10.0.0.3:8080 max_fails=3 fail_timeout=15s;

        keepalive 64;
        keepalive_requests 1000;
        keepalive_timeout 60s;
    }

    server {
        listen 80;
        server_name _;
        return 301 https://$host$request_uri;
    }

    server {
        listen 443 ssl;
        http2 on;
        server_name example.com;

        ssl_certificate     /etc/nginx/ssl/example.com.pem;
        ssl_certificate_key /etc/nginx/ssl/example.com.key;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_session_cache shared:SSL:10m;
        ssl_session_timeout 1d;

        add_header X-Content-Type-Options nosniff always;
        add_header X-Frame-Options SAMEORIGIN always;
        add_header Strict-Transport-Security "max-age=31536000" always;

        # ── 静态资源 ──
        location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff2?)$ {
            root /data/static;
            expires 30d;
            add_header Cache-Control "public, immutable";
            access_log off;
            try_files $uri =404;
        }

        # ── 健康检查（不记日志、不限流）──
        location = /health {
            access_log off;
            proxy_pass http://app_backend/actuator/health;
            proxy_connect_timeout 2s;
            proxy_read_timeout 2s;
        }

        # ── 普通 API ──
        location /api/ {
            limit_req zone=api_limit burst=100 nodelay;
            limit_req_status 429;
            limit_conn conn_limit 50;
            limit_conn_status 429;

            proxy_pass http://app_backend;
            proxy_http_version 1.1;
            proxy_set_header Connection "";
            proxy_set_header Host              $host;
            proxy_set_header X-Real-IP         $remote_addr;
            proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            proxy_connect_timeout 5s;
            proxy_send_timeout    60s;
            proxy_read_timeout    60s;

            proxy_next_upstream error timeout http_502 http_503 http_504;
            proxy_next_upstream_tries 2;
            proxy_next_upstream_timeout 10s;
        }

        # ── 慢接口（导出报表）──
        location /api/report/export {
            proxy_pass http://app_backend;
            proxy_http_version 1.1;
            proxy_set_header Connection "";
            proxy_set_header Host            $host;
            proxy_set_header X-Real-IP       $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;

            proxy_connect_timeout 5s;
            proxy_send_timeout    300s;
            proxy_read_timeout    300s;
            proxy_buffering       off;      # 大响应不缓冲（流式返回）
        }

        # ── WebSocket ──
        location /ws/ {
            proxy_pass http://app_backend;
            proxy_http_version 1.1;
            proxy_set_header Upgrade    $http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host       $host;
            proxy_read_timeout 3600s;       # 长连接
        }

        # ── 前端 SPA ──
        location / {
            root /data/web;
            index index.html;
            try_files $uri $uri/ /index.html;   # history 路由
        }
    }
}
```

### 3.2 灰度发布（按权重）

```nginx
upstream app_backend {
    server 10.0.0.1:8080 weight=9;    # 老版本 90%
    server 10.0.0.2:8080 weight=1;    # 新版本 10%
}
```

**问题**：**`nginx -s reload` 会重置连接**，且**权重是静态的**（改权重必须 reload）。

**更好的方案**：**按 Header / Cookie / 用户 ID 灰度**。

```nginx
# 按 Cookie 灰度
map $cookie_gray $backend_pool {
    default    "prod_pool";
    "1"        "gray_pool";
}

upstream prod_pool { server 10.0.0.1:8080; }
upstream gray_pool { server 10.0.0.2:8080; }

server {
    location /api/ {
        proxy_pass http://$backend_pool;
    }
}
```

**⚠️ `proxy_pass` 用变量时的坑**：**一旦 `proxy_pass` 里出现变量，Nginx 就不再用 `upstream` 的 `keepalive`**（会退化为短连接）。**同时必须配 `resolver`**（如果变量是域名）。

### 3.3 排查用的日志分析

```bash
# ① 按状态码统计
awk '{print $9}' access.log | sort | uniq -c | sort -rn | head

# ② 找出最慢的 20 个请求（urt = upstream_response_time）
awk -F'urt=' '{split($2,a," "); print a[1], $0}' access.log \
  | sort -rn | head -20

# ③ 统计 502 的来源 URL
awk '$9 == 502 {print $7}' access.log | sort | uniq -c | sort -rn | head

# ④ 实时观察（含 upstream 状态）
tail -f access.log | awk '{print $9, $7, $NF}'

# ⑤ 找出「Nginx 等后端很久」的请求（urt 大但 rt 也大）
awk -F'urt=' '{split($2,a," "); if (a[1]+0 > 3) print}' access.log | head
```

**关键字段含义**：

| 变量 | 含义 |
|---|---|
| `$request_time` | **Nginx 从收到请求到发出响应的总时间** |
| `$upstream_connect_time` | 与后端建连时间 |
| `$upstream_header_time` | 后端返回「首字节」的时间 |
| `$upstream_response_time` | 后端返回「完整响应」的时间 |

**诊断逻辑**：

```
rt 大，urt 小        → 慢在「Nginx 到客户端」（客户端网络慢 / 大文件）
rt 大，urt 也大      → 慢在后端
uct 大               → 后端「建连慢」（连接池满 / 后端过载）
uht 大，urt 大       → 后端「处理慢」
uht 小，urt 大       → 后端「边算边发」（流式响应，正常）
```

### 3.4 平滑升级与热加载

```bash
# ① 检查配置语法（必做！）
nginx -t

# ② 平滑重载（不中断连接）
nginx -s reload

# ③ 平滑升级二进制（不停机）
# 替换 nginx 二进制后
nginx -s USR2        # 启动新 master（生成 nginx.pid.oldbin）
kill -WINCH <旧 master pid>   # 旧 worker 优雅退出
kill -QUIT <旧 master pid>    # 确认无误后，关闭旧 master

# ④ 回滚（如果新版本有问题）
kill -HUP <旧 master pid>     # 恢复旧 worker
kill -TERM <新 master pid>    # 关闭新 master
```

**⚠️ `nginx -t` 一定要做**：**配置语法错误 → `reload` 失败 → 但旧配置还在跑（安全）**。**但如果直接 `restart` → 服务全挂**。

---

## 4. 版本对照

| 版本 | 关键变化 |
|---|---|
| **1.9.5** | `http2` 支持（替代 SPDY） |
| **1.11.5** | `proxy_next_upstream_tries`（限制重试次数） |
| **1.13.0** | `worker_cpu_affinity auto` |
| **1.13.10** | `proxy_next_upstream` 支持 `http_429` |
| **1.15.1** | `random two least_conn`（大规模集群） |
| **1.17.0** | `ssl_early_data`（TLS 1.3 0-RTT） |
| **1.19.0** | `keepalive_timeout` 支持 `upstream` 块 |
| **1.21.0** | `ssl_conf_command`（细粒度 OpenSSL 配置） |
| **1.23.0** | `ssl_protocols` 支持 TLSv1.3 单独配置 |
| **1.25.1** | **`http2 on;` 独立指令**（`listen ... http2` 废弃） |
| **1.25.4** | 修复 HTTP/2 严重漏洞（CVE-2023-44487，Rapid Reset） |
| **1.27.0** | `proxy_pass` 支持 `trailers` |

**1.25.1 的 `http2` 语法变化**：

```nginx
# 旧写法（1.25.1 前）
listen 443 ssl http2;

# 新写法（1.25.1+，推荐）
listen 443 ssl;
http2 on;
```

**原因**：**旧写法无法区分「不同 server 块的 http2 设置」**（`listen` 是共享的）。

**CVE-2023-44487（Rapid Reset）**：**HTTP/2 的「快速重置」攻击**——攻击者发送大量 `RST_STREAM` 帧，**Nginx 会为每个流分配资源但不释放** → **CPU 和内存被打满**。

**修复**：**升级到 1.25.4+ / 1.24.0+ / 1.22.1+**，或**限制 `keepalive_requests`**。

```nginx
http2_max_concurrent_streams 128;   # 限制单连接并发流数
keepalive_requests 1000;            # 限制单连接请求数
```

---

## 5. 对比与选型

### 5.1 Nginx vs 其他网关

| 维度 | Nginx | OpenResty | APISIX | Spring Cloud Gateway | Envoy |
|---|---|---|---|---|---|
| **定位** | 反向代理/静态 | Nginx + Lua | 云原生 API 网关 | Java 微服务网关 | Service Mesh 数据面 |
| **性能** | ★★★★★ | ★★★★★ | ★★★★ | ★★★ | ★★★★★ |
| **动态配置** | ❌（需 reload） | ✅（Lua + 共享字典） | **✅（etcd）** | ✅（Java 内存） | ✅（xDS） |
| **插件生态** | 少（C 模块） | 中（Lua 包） | **丰富（Lua）** | 中（Java） | 中（C++/Wasm） |
| **学习成本** | 低 | 中（要会 Lua） | 中 | **低（Java 开发者）** | 高 |
| **适用** | 通用入口 | 需要动态逻辑 | **云原生 API 网关** | Spring Cloud 体系 | K8s / Mesh |

**选型**：

```
纯静态 + 反向代理                 → Nginx
需要在网关做「鉴权/限流/灰度」      → OpenResty / APISIX
Spring Cloud 全家桶               → Spring Cloud Gateway
K8s + Service Mesh                → Envoy / Istio
```

### 5.2 负载均衡算法选型

| 场景 | 算法 |
|---|---|
| 后端同构、请求耗时均匀 | **轮询（默认）** |
| 后端配置不同（8C vs 4C） | **加权轮询** |
| 请求耗时差异大（有慢接口） | **`least_conn`** |
| 需要会话保持 | `ip_hash`（**不推荐**，改用 Redis 会话） |
| 后端有本地缓存 | **一致性哈希**（`hash $uri consistent`） |
| 大规模集群（> 50 台） | **`random two least_conn`** |

### 5.3 超时参数速查

| 参数 | 默认值 | 建议 |
|---|---|---|
| `client_header_timeout` | 60s | 10s（防慢速攻击） |
| `client_body_timeout` | 60s | 10s |
| `keepalive_timeout`（客户端） | 75s | 65s |
| `send_timeout` | 60s | 10s |
| `proxy_connect_timeout` | 60s | **5s** |
| `proxy_send_timeout` | 60s | 60s（上传大文件时调大） |
| `proxy_read_timeout` | 60s | **60s**（慢接口单独 300s） |

**⚠️ 核心原则**：**「客户端超时 > Nginx 超时 > 后端超时」**，否则会出现「后端还在算，Nginx 已断开，客户端已放弃」的浪费。

```
客户端 30s > Nginx 25s > 后端读超时 20s
```

---

## 6. 常见坑

### 6.1 坑一：`proxy_pass` 带 `/` 导致路径错乱

```nginx
location /api/ {
    proxy_pass http://backend/;      # ❌ 后端收到的是 /user/1，不是 /api/user/1
}
```

**修复**：确认后端路由前缀，决定带不带 `/`。

### 6.2 坑二：`proxy_read_timeout` 太短导致 504

```nginx
proxy_read_timeout 5s;    # ❌ 后端稍慢就 504
```

**修复**：默认 60s，慢接口单独配 300s。

### 6.3 坑三：没配 `keepalive` 导致后端端口耗尽

```
现象：高峰期大量 502，后端日志「Cannot assign requested address」
原因：Nginx → 后端用短连接，TIME_WAIT 堆积
修复：upstream 配 keepalive + proxy_http_version 1.1 + Connection ""
```

### 6.4 坑四：`keepalive` 配了但没生效

```nginx
upstream backend {
    server 10.0.0.1:8080;
    keepalive 64;                    # ✅ 配了
}
location / {
    proxy_pass http://backend;       # ❌ 缺下面两行 → 不生效
}
```

**修复**：**三行缺一不可**（`keepalive` + `proxy_http_version 1.1` + `Connection ""`）。

### 6.5 坑五：`worker_connections` 够但 `nofile` 不够

```nginx
worker_connections 65535;
# 但 worker_rlimit_nofile 没配 → 默认 1024
```

**后果**：**实际只能开 1024 个连接**，日志报 `too many open files`。

**修复**：

```nginx
worker_rlimit_nofile 65535;
```

**同时要改系统限制**：

```bash
# /etc/security/limits.conf
nginx soft nofile 65535
nginx hard nofile 65535
```

### 6.6 坑六：`location` 正则与 `^~` 优先级搞错

```nginx
location ~ \.js$ { ... }
location ^~ /static/ { ... }

# /static/app.js → 命中 ^~（不是正则）
```

**修复**：**记住「精确 > `^~` > 正则 > 普通前缀」**。

### 6.7 坑七：`limit_req` 用了 `$remote_addr` 而非 `$binary_remote_addr`

**后果**：**共享内存效率低 2.5 倍**（能存的 IP 数少很多）。

### 6.8 坑八：`limit_req` 不加 `nodelay` 导致请求排队

```nginx
limit_req zone=api burst=20;    # ❌ 第 11~30 个请求排队等待
```

**修复**：加 `nodelay`（突发立即处理）。

### 6.9 坑九：以为 Nginx 限流是「集群级」

```
3 台 Nginx × rate=10r/s → 实际限流 30r/s
```

**修复**：需要集群限流就用 Redis / OpenResty 共享字典。

### 6.10 坑十：`gzip_types` 没加 `application/json`

```nginx
gzip on;
# ❌ 默认只压缩 text/html → JSON 响应没压缩
```

**修复**：显式列出 `application/json`、`application/javascript`、`text/css`。

### 6.11 坑十一：压缩了图片

```nginx
gzip_types image/jpeg image/png;   # ❌ 图片已压缩，再 gzip 变大
```

**修复**：**不要压缩 `image/*`、`video/*`、`application/zip`**。

### 6.12 坑十二：`expires` 配了但文件名没 hash

```nginx
expires 30d;    # 但文件名是 app.js（无 hash）
    ↓
发版后用户 30 天内还是旧版本
```

**修复**：**文件名带 hash**（`app.a1b2c3.js`）+ `immutable`。

### 6.13 坑十三：`try_files` 顺序写错

```nginx
location / {
    try_files $uri /index.html =404;   # ❌ =404 永远走不到
}
```

**`try_files` 的最后一个参数是「兜底」**，前面的都是「尝试」。

```nginx
try_files $uri $uri/ /index.html;      # ✅ SPA 标准写法
try_files $uri $uri/ =404;             # ✅ 严格 404
```

### 6.14 坑十四：`add_header` 在 `location` 里「覆盖」了 `server` 的

```nginx
server {
    add_header X-Frame-Options SAMEORIGIN;
    location /api/ {
        add_header X-Custom "v1";
        # ❌ X-Frame-Options 丢了！
    }
}
```

**原因**：**`add_header` 是「继承性覆盖」**——**子块只要有一个 `add_header`，就不再继承父块的**。

**修复**：**用 `always` 参数，或在子块里重复声明**。

```nginx
location /api/ {
    add_header X-Frame-Options SAMEORIGIN;    # 重复声明
    add_header X-Custom "v1";
}
```

**这是 Nginx 最隐蔽的坑之一**（安全 Header 静默丢失）。

### 6.15 坑十五：`proxy_set_header Host` 没设

```nginx
proxy_pass http://backend;    # ❌ Host 头是 upstream 的名字（10.0.0.1:8080）
```

**后果**：**后端基于 Host 做路由/多租户 → 全部失效**；**Spring Boot 生成的绝对 URL 错误**。

**修复**：`proxy_set_header Host $host;`

### 6.16 坑十六：上传大文件 413

```
413 Request Entity Too Large
```

**修复**：`client_max_body_size 20m;`（默认 1MB）。

**⚠️ 注意位置**：**要放在 `http` / `server` / `location` 块里**，且**子块会覆盖父块**。

### 6.17 坑十七：`nginx -s reload` 后旧 worker 不退出

```
现象：内存持续上涨，ps 看到很多 nginx worker
原因：长连接/长轮询请求一直不结束 → 旧 worker 无法退出
```

**修复**：

```nginx
worker_shutdown_timeout 30s;    # 强制旧 worker 30 秒后退出
```

### 6.18 坑十八：`proxy_buffering on` 导致流式响应卡住

```nginx
# SSE / 大文件下载
location /stream/ {
    proxy_pass http://backend;
    proxy_buffering on;      # ❌ 默认开，会「攒满缓冲区」才发
}
```

**修复**：`proxy_buffering off;`（流式场景）。

### 6.19 坑十九：WebSocket 握手失败（400/426）

```nginx
location /ws/ {
    proxy_pass http://backend;
    # ❌ 缺 Upgrade / Connection 头
}
```

**修复**：

```nginx
proxy_http_version 1.1;
proxy_set_header Upgrade    $http_upgrade;
proxy_set_header Connection "upgrade";
```

### 6.20 坑二十：`server_tokens` 暴露版本号

```nginx
# 默认：Server: nginx/1.25.4
server_tokens off;    # → Server: nginx
```

**安全考虑**：**不暴露具体版本，减少「针对特定版本的攻击」**。

---

## 7. 自测

### Q1：Nginx 为什么能用几个进程扛住十万并发？

**答**：**事件驱动（epoll）+ 异步非阻塞**。每个 worker 单线程管理成千上万个连接，**只在「有事件就绪」时才处理**，没有「一连接一线程」的栈开销和切换开销。

### Q2：`worker_processes` 和 `worker_connections` 怎么配？

**答**：`worker_processes auto`（= CPU 核数）；`worker_connections` 按「单机最大并发 ÷ worker 数」定，**但要注意每个代理请求消耗 2 个连接**，且 `worker_rlimit_nofile` 必须 ≥ `worker_connections × 2`。

### Q3：`location` 的匹配优先级？

**答**：**精确 `=` > 前缀阻断 `^~` > 正则 `~`/`~*`（按配置顺序，第一个命中）> 最长普通前缀 > 通用 `/`**。

### Q4：`proxy_pass http://backend;` 和 `proxy_pass http://backend/;` 的区别？

**答**：**不带路径 → 原样保留完整 URI**（含 `location` 前缀）；**带路径 → 用该路径替换 `location` 匹配到的部分**。

### Q5：502 / 504 / 499 分别是谁的问题？

**答**：**502 = 后端连不上或响应非法**（后端挂了/端口没监听）；**504 = 后端响应超时**（后端太慢）；**499 = 客户端主动断开**（用户关了页面，或客户端超时 < 后端响应时间）。

### Q6：为什么后端会「端口耗尽」？怎么解决？

**答**：**Nginx 到后端默认用短连接**，每个请求新建 TCP → 主动关闭方进入 `TIME_WAIT`（60 秒）→ 高频请求下 TIME_WAIT 堆积 → 本地端口耗尽。**解决：upstream 配 `keepalive` + `proxy_http_version 1.1` + `Connection ""`**。

### Q7：`keepalive` 配了为什么不生效？

**答**：**缺了 `proxy_http_version 1.1` 或 `proxy_set_header Connection ""`**。HTTP/1.0 不支持长连接；且不清空 `Connection` 头会发 `Connection: close`。

### Q8：`limit_req` 的 `burst` 和 `nodelay` 是什么？

**答**：`burst` = **允许的突发请求数（桶容量）**；不加 `nodelay` 时超出的请求**排队延迟处理**；加 `nodelay` 则**突发请求立即处理**，只有超过 `rate + burst` 才拒绝。

### Q9：Nginx 限流是集群级的吗？

**答**：**不是，是单实例的**。3 台 Nginx 各配 `rate=10r/s`，实际集群限流是 30r/s。**需要集群限流要用 Redis + Lua 或 OpenResty 共享字典**。

### Q10：`X-Forwarded-For` 怎么取真实 IP？有什么风险？

**答**：Nginx 用 `$proxy_add_x_forwarded_for` 追加。**风险是客户端可伪造**——直接访问时带 `X-Forwarded-For: 1.1.1.1`，Nginx 会追加在**后面**。**正确做法：用 `set_real_ip_from` 只信任已知代理，或取「倒数第 N 个」**。

### Q11：`add_header` 为什么在 `location` 里会「丢失」父块的设置？

**答**：**`add_header` 是「覆盖式继承」**——子块只要出现一个 `add_header`，就**完全不再继承父块的 `add_header`**。**修复：在子块重复声明，或用 `always` 参数**。

### Q12：`proxy_read_timeout` 是「总时长」吗？

**答**：**不是，是「两次读操作之间的最大间隔」**。所以长轮询/SSE 只要**有数据持续发送**（间隔 < 超时），就不会超时。

### Q13：`ip_hash` 为什么不推荐？

**答**：① 后端增减导致大量 IP 重新映射（会话丢失）；② NAT/代理导致大量用户共享 IP（负载不均）；③ 移动网络 IP 变化（会话丢失）。**更好方案：会话存 Redis**。

### Q14：`nginx -s reload` 是零中断吗？有什么代价？

**答**：**对「新请求」零中断**（旧 worker 处理完在途请求才退出）。**代价**：① 若在途请求很慢（长轮询），旧 worker 长期存活 → **内存翻倍**；② 需要 `worker_shutdown_timeout` 兜底。

---

## 8. 延伸阅读

| 主题 | 去哪看 |
|---|---|
| HTTP 协议细节 | 第 9 卷第 1 章 |
| TCP 与 TIME_WAIT | 第 9 卷第 1 章 |
| 限流算法（令牌桶/漏桶） | 第 9 卷第 14 章 |
| 会话与分布式 Session | 第 9 卷第 13 章 |
| Docker 部署 Nginx | **本卷第 9 章** |
| 缓存与 CDN | **本卷第 4 章** |
| Nginx 官方文档「ngx_http_proxy_module」 | nginx.org |
| 《Nginx 高性能Web服务器实战教程》 | 陶辉 |

---

## 本章小结

```
进程模型：master（管理）+ worker（处理），worker 数 = CPU 核数
性能来源：epoll + 异步非阻塞 + sendfile 零拷贝

location 优先级：
  精确 = > 前缀阻断 ^~ > 正则 ~ > 普通前缀 > 通用 /

proxy_pass：
  不带路径 → 原样保留
  带路径   → 替换 location 前缀

后端长连接（三行缺一不可）：
  upstream { keepalive 64; }
  proxy_http_version 1.1;
  proxy_set_header Connection "";

错误归因：
  502 → 后端连不上
  504 → 后端太慢（proxy_read_timeout）
  499 → 客户端先断开
  503 → Nginx 自身（限流 / 连接数满）

超时原则：
  客户端 > Nginx > 后端
```

**下一章**：Nginx 解决了「流量怎么进来」，而**「应用怎么打包、怎么部署、怎么保证环境一致」**是另一条主线。**Docker** 用「镜像 + 分层 + 命名空间」把「在我机器上能跑」变成「在哪都能跑」——但**镜像为什么越做越大、容器为什么内存超限被杀、数据为什么一重启就没了**，是每个后端都要过的坎。

→ [第 9 章 · Docker](./09-Docker.md)