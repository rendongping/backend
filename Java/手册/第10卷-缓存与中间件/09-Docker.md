# 第 9 章 · Docker

> **一句话结论**：容器不是「轻量级虚拟机」，而是**「被内核限制和隔离的一组进程」**。它靠 **Namespace（看见什么）** + **Cgroups（能用多少）** + **UnionFS（分层文件系统）** 三件事实现「隔离」与「打包」，**没有自己的内核**。
> **核心矛盾**：**容器的「轻」来自「共享内核」，「脆」也来自「共享内核」**——容器里看到的内存/CPU 是**宿主机视角**，所以 **JVM 在容器里默认按宿主机内存算堆大小，然后被 cgroup OOM Killer 杀掉**（这是 Java 上容器最常见的事故）。
> **学完的标准**：能写出**多阶段构建**的生产级 Dockerfile（镜像从 800MB 降到 80MB），能解释「容器内存超限为什么不是抛 OOM 而是被 kill」，能说清「数据卷为什么必须用、`-v` 和 `--mount` 有什么区别」。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. JVM 堆内存参数（`-Xmx` / `-Xms`） | 第 6 卷第 7 章 |
| 2. 什么是 OOM Killer | 第 6 卷第 8 章 |
| 3. Linux 进程与文件系统基础 | —— |
| 4. TCP 端口与端口映射 | 第 9 卷第 1 章 |
| 5. Nginx 反向代理 | **本卷第 8 章** |
| 6. Redis 持久化（RDB/AOF 文件位置） | **本卷第 2 章** |
| 7. 什么是「不可变基础设施」 | —— |

**特别提醒**：**第 1、2 题是本章的核心**。**容器里跑 Java 的第一大坑，就是「JVM 不知道自己在容器里」**。

---

## 1. 它解决什么问题

### 1.1 容器 vs 虚拟机

```
虚拟机：
  ┌─────────────────────────────┐
  │ App + 依赖库                 │
  ├─────────────────────────────┤
  │ Guest OS（完整内核，GB 级）   │  ← 每个 VM 一个内核
  ├─────────────────────────────┤
  │ Hypervisor（VMware/KVM）     │
  ├─────────────────────────────┤
  │ Host OS                      │
  ├─────────────────────────────┤
  │ 硬件                          │
  └─────────────────────────────┘
  启动：分钟级   体积：GB   隔离：强（硬件级）

容器：
  ┌──────────┬──────────┬──────────┐
  │ App A    │ App B    │ App C    │
  │ 依赖库    │ 依赖库    │ 依赖库    │
  ├──────────┴──────────┴──────────┤
  │ Container Runtime（Docker）    │  ← 只是「进程」
  ├────────────────────────────────┤
  │ Host OS 内核（共享！）          │  ← 所有容器共用一个内核
  ├────────────────────────────────┤
  │ 硬件                            │
  └────────────────────────────────┘
  启动：秒级   体积：MB   隔离：中（内核级）
```

| 维度 | 虚拟机 | 容器 |
|---|---|---|
| **隔离级别** | 硬件虚拟化（强） | 内核 Namespace（中） |
| **启动时间** | 分钟级 | **秒级/毫秒级** |
| **体积** | GB | **MB** |
| **单机密度** | 几十个 | **几百上千个** |
| **内核** | 各自独立 | **共享宿主机内核** |
| **安全隔离** | 强 | **弱**（内核漏洞可逃逸） |
| **异构 OS** | ✅（Linux 上跑 Windows） | ❌（Linux 只能跑 Linux 容器） |

**关键结论**：**容器「轻」是因为「不虚拟化内核」，也「不安全」是因为「共享内核」**。

### 1.2 解决了什么问题

| 问题 | 容器怎么解决 |
|---|---|
| **「在我机器上能跑」** | **镜像**把「代码 + 依赖 + 运行时 + 配置」打包在一起 |
| **环境不一致** | 镜像**不可变**，开发/测试/生产用同一个镜像 |
| **部署慢** | 镜像拉取 + 启动，**秒级**（不需要装 JDK、配环境） |
| **资源利用率低** | 单机跑几十个容器（vs 几个 VM） |
| **扩缩容慢** | `docker run` 一条命令，K8s 可自动扩缩 |
| **回滚困难** | 镜像有 tag，**回滚 = 换 tag** |

### 1.3 容器解决不了什么

| 问题 | 说明 |
|---|---|
| **内核隔离** | 容器共享宿主机内核，**内核漏洞可逃逸**（需 gVisor / Kata 加固） |
| **跨 OS** | Linux 容器不能跑在 Windows 内核上（WSL2 是隐藏的 Linux VM） |
| **状态管理** | 容器**无状态**才好用；有状态（DB）要配数据卷 |
| **网络复杂** | 多容器通信、服务发现要靠 Docker Network / K8s |
| **编排** | 单机 Docker 不够，**多机要 K8s** |

### 1.4 本章要解决的问题

| # | 问题 |
|---|---|
| 1 | 镜像分层是什么？为什么「改一行代码」不会让镜像变大？ |
| 2 | 为什么 `RUN apt-get update && apt-get install` 要写在一行？ |
| 3 | 多阶段构建怎么把镜像从 800MB 降到 80MB？ |
| 4 | `CMD` 和 `ENTRYPOINT` 的区别？ |
| 5 | JVM 在容器里为什么会「按宿主机内存算堆」？怎么修？ |
| 6 | 容器内存超限为什么是 `OOMKilled` 而不是 `OutOfMemoryError`？ |
| 7 | `-v` 和 `--mount` 有什么区别？ |
| 8 | 容器的数据为什么会「一重启就没了」？ |
| 9 | `bridge` / `host` / `none` 网络怎么选？ |
| 10 | 容器间怎么互相访问？ |
| 11 | Dockerfile 有哪些安全红线？ |

---

## 2. 核心原理

### 2.1 三大基石

```
① Namespace（命名空间）→ 「看见什么」
   PID     进程 ID 空间（容器内 PID 1）
   NET     网络栈（独立 IP、端口）
   MNT     挂载点（独立文件系统视图）
   UTS     主机名
   IPC     进程间通信
   USER    用户/组
   CGROUP  cgroup 视图

② Cgroups（控制组）→ 「能用多少」
   CPU     配额（--cpus=2）
   内存    上限（--memory=1g）
   IO      读写限速
   PIDs    进程数上限

③ UnionFS（联合文件系统）→ 「分层文件系统」
   overlay2：镜像层「只读」，容器层「可写」
```

**一句话**：**Namespace 让容器「以为自己是独立的」，Cgroups 让容器「不能超用」，UnionFS 让容器「启动快、占空间小」**。

### 2.2 镜像分层

```
┌─────────────────────────┐
│ 容器可写层（Container）   │  ← 读写，容器删除就没了
├─────────────────────────┤
│ 层 4：COPY app.jar       │  ← 只读
├─────────────────────────┤
│ 层 3：RUN mvn package    │  ← 只读
├─────────────────────────┤
│ 层 2：COPY pom.xml       │  ← 只读
├─────────────────────────┤
│ 层 1：FROM eclipse-temurin│  ← 只读（基础镜像）
└─────────────────────────┘
```

**关键特性**：

| 特性 | 说明 |
|---|---|
| **每层只读** | 镜像层不可变，**容器层才可写** |
| **层可复用** | 不同镜像共享相同层（**省磁盘、省带宽**） |
| **写时复制（CoW）** | 修改文件时，**从只读层复制到可写层再改** |
| **层数越少越好** | 每层有元数据开销，且**超过 125 层会报错** |

**为什么「改一行代码」不会让镜像变大**：

```
Dockerfile：
  FROM openjdk:17
  COPY pom.xml .              ← 层 A（依赖不变 → 缓存命中）
  RUN mvn dependency:go-offline  ← 层 B（缓存命中）
  COPY src ./src              ← 层 C（代码变了 → 缓存失效）
  RUN mvn package             ← 层 D（重新执行）

只改代码 → 只重建 C、D 两层 → A、B 层复用缓存
```

**⚠️ 这就是「为什么 `COPY pom.xml` 要在 `COPY src` 之前」**——**让「不常变的」在前，「常变的」在后**，最大化缓存命中。

### 2.3 为什么 `RUN` 要合并

```dockerfile
# ❌ 三个层，每层都带着「下载的 deb 包」
RUN apt-get update
RUN apt-get install -y curl
RUN rm -rf /var/lib/apt/lists/*

# 结果：层 1 有 apt 索引（30MB），层 2 有安装包（50MB），层 3 删了但层 1、2 还在
# 镜像大小 = 30 + 50 + ... （删除不减小镜像！）
```

```dockerfile
# ✅ 一个层，删除在同一层 → 最终层里没有残留
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*
```

**核心原理**：**UnionFS 的「删除」只是在「容器层」加一个「白障（whiteout）」标记，底层文件依然存在**。**只有「同一层内的删除」才真正不占空间**。

**同理**：

```dockerfile
# ❌ 密码留在层里（即使后面删了，也能从历史层提取）
COPY secret.txt /app/
RUN rm /app/secret.txt

# ✅ 用 BuildKit 的 secret 挂载
RUN --mount=type=secret,id=mysecret cat /run/secrets/mysecret
```

### 2.4 多阶段构建

**问题**：**编译需要 JDK + Maven（800MB），运行只需要 JRE（180MB）**。

```dockerfile
# ❌ 单阶段：镜像 800MB
FROM maven:3.9-eclipse-temurin-17
WORKDIR /app
COPY . .
RUN mvn clean package -DskipTests
CMD ["java", "-jar", "target/app.jar"]
# 结果：镜像里有 Maven、源码、.m2 仓库 → 800MB+
```

```dockerfile
# ✅ 多阶段：镜像 180MB
# ── 阶段 1：构建 ──
FROM maven:3.9-eclipse-temurin-17 AS builder
WORKDIR /build
COPY pom.xml .
RUN mvn dependency:go-offline -B
COPY src ./src
RUN mvn clean package -DskipTests -B

# ── 阶段 2：运行 ──
FROM eclipse-temurin:17-jre-alpine
WORKDIR /app
COPY --from=builder /build/target/app.jar app.jar
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "app.jar"]
# 结果：只有 JRE + jar → 180MB
```

**`COPY --from=builder`**：**只从 builder 阶段复制「产物」，其他一切（源码、Maven、.m2）都被丢弃**。

**进一步优化**：

```dockerfile
# 1. 分层 jar（Spring Boot 2.3+）：依赖层和业务层分开，改代码只重建业务层
RUN java -Djarmode=layertools -jar app.jar extract
COPY --from=builder /build/dependencies/ ./
COPY --from=builder /build/spring-boot-loader/ ./
COPY --from=builder /build/snapshot-dependencies/ ./
COPY --from=builder /build/application/ ./
ENTRYPOINT ["java", "org.springframework.boot.loader.launch.JarLauncher"]

# 2. 用 jlink 裁剪 JRE（只保留用到的模块）→ 从 180MB 到 60MB
# 3. 用 distroless 基础镜像（无 shell、无包管理器）→ 更安全
FROM gcr.io/distroless/java17-debian12
```

### 2.5 `CMD` vs `ENTRYPOINT` vs `RUN`

| 指令 | 执行时机 | 能否被 `docker run` 覆盖 |
|---|---|---|
| **`RUN`** | **构建时**（`docker build`） | — |
| **`CMD`** | 容器启动时 | **✅ 完全覆盖**（`docker run image <新命令>`） |
| **`ENTRYPOINT`** | 容器启动时 | 需要用 `--entrypoint` 覆盖 |

**组合规则**：

```dockerfile
ENTRYPOINT ["java", "-jar", "app.jar"]
CMD ["--spring.profiles.active=prod"]
# 最终命令：java -jar app.jar --spring.profiles.active=prod

# docker run myapp --spring.profiles.active=dev
# → java -jar app.jar --spring.profiles.active=dev（CMD 被覆盖，ENTRYPOINT 保留）
```

**这就是「`ENTRYPOINT` 定命令，`CMD` 定默认参数」的标准用法**。

**⚠️ `shell` 形式 vs `exec` 形式**：

```dockerfile
# exec 形式（推荐）：PID 1 是 java 进程 → 能收到 SIGTERM → 优雅停机
ENTRYPOINT ["java", "-jar", "app.jar"]

# shell 形式：PID 1 是 /bin/sh -c → java 是子进程 → SIGTERM 发给 sh，java 收不到
ENTRYPOINT java -jar app.jar
```

**后果**：**`docker stop` 会等 10 秒超时后 `SIGKILL` → 优雅停机失效 → 请求被中断**。

**修复**：用 `exec` 形式，或加 `exec`：

```dockerfile
ENTRYPOINT exec java -jar app.jar
```

### 2.6 JVM 在容器里的内存问题

**根因**：**JDK 8u131 之前，JVM 读 `/proc/meminfo` 拿「宿主机内存」，不读 cgroup 限制**。

```
宿主机 64GB
容器 --memory=2g
    ↓
JVM 看到 64GB → 默认 -Xmx = 64GB / 4 = 16GB
    ↓
容器实际只能用 2GB → 超过 → 被 cgroup OOM Killer 杀掉（exit code 137）
```

**⚠️ 关键区别**：

| 现象 | 原因 |
|---|---|
| **`java.lang.OutOfMemoryError: Java heap space`** | **JVM 堆内**分配失败（`-Xmx` 到了） |
| **容器 `OOMKilled` / exit code 137** | **cgroup** 内存超限，**内核直接 `SIGKILL`**（JVM 来不及抛异常） |

**后者更常见，也更难排查**：**没有 Java 异常栈，只有 `docker inspect` 里的 `OOMKilled: true`**。

**修复方案**：

```dockerfile
# JDK 8u191+ / JDK 10+：自动感知 cgroup
# JDK 8u131~8u190：需要手动开启
ENTRYPOINT ["java", \
  "-XX:+UnlockExperimentalVMOptions", \
  "-XX:+UseCGroupMemoryLimitForHeap", \
  "-jar", "app.jar"]
```

```dockerfile
# JDK 8u191+ / JDK 11+：默认开启 UseContainerSupport
# 推荐显式设置「堆占容器内存的百分比」
ENTRYPOINT ["java", \
  "-XX:MaxRAMPercentage=75.0", \
  "-XX:InitialRAMPercentage=75.0", \
  "-jar", "app.jar"]
```

**为什么是 75% 而不是 100%**：

```
容器内存 2GB
  ├─ JVM 堆（MaxRAMPercentage）      1.5GB（75%）
  ├─ Metaspace                       100MB
  ├─ 线程栈（500 线程 × 1MB）        500MB  ← 容易被忽略！
  ├─ 直接内存（Netty/NIO）           100MB
  ├─ CodeCache                       50MB
  └─ JVM 自身 + GC 结构              100MB
  ─────────────────────────────────────
  合计 ≈ 2.35GB > 2GB  → OOMKilled！
```

**⚠️ 线程栈是大坑**：**`-Xss1m` × 500 线程 = 500MB**，这部分**不在堆里**。

**完整的内存规划**：

```dockerfile
# 容器 2GB，堆 1.2GB（60%），留 800MB 给非堆
ENTRYPOINT ["java", \
  "-XX:MaxRAMPercentage=60", \
  "-XX:MaxMetaspaceSize=256m", \
  "-Xss512k", \
  "-XX:MaxDirectMemorySize=256m", \
  "-XX:+HeapDumpOnOutOfMemoryError", \
  "-XX:HeapDumpPath=/dumps", \
  "-jar", "app.jar"]
```

**验证**：

```java
// 启动时打印「容器感知」结果
// -XX:+PrintFlagsFinal | grep -i maxheap
// -Xlog:os+container=trace（JDK 11+）

// 代码里检查
Runtime.getRuntime().maxMemory();   // 应该是容器内存的 60%，不是宿主机的
```

### 2.7 网络模式

| 模式 | 命令 | 特点 | 适用 |
|---|---|---|---|
| **bridge**（默认） | `-p 8080:8080` | 独立 IP + NAT + 端口映射 | **绝大多数场景** |
| **host** | `--network host` | **共享宿主机网络栈**（无 NAT） | 性能敏感（高频交易） |
| **none** | `--network none` | 只有 lo | 极高安全隔离 |
| **container** | `--network container:xxx` | 共享另一个容器的网络 | Sidecar 模式 |
| **自定义 bridge** | `docker network create` | **内置 DNS**（按名字访问） | **多容器协作（推荐）** |
| **overlay** | Swarm | 跨主机网络 | 多机集群 |

**⚠️ 默认 `bridge` 的坑**：**只能通过 IP 访问，不能通过容器名**。

```bash
# 默认 bridge
docker run -d --name redis redis
docker run --rm --link redis redis redis-cli -h redis ping   # 需要 --link（已废弃）
```

**✅ 正确做法：自定义网络（内置 DNS）**：

```bash
docker network create app-net
docker run -d --name redis --network app-net redis
docker run -d --name app   --network app-net myapp
# app 容器里可以直接用 "redis" 作为主机名
```

```yaml
# docker-compose.yml
services:
  app:
    build: .
    environment:
      SPRING_REDIS_HOST: redis      # ✅ 直接用服务名
  redis:
    image: redis:7-alpine
networks:
  default:
    name: app-net
```

**`host` 模式的价值**：

```
bridge 模式：请求 → iptables NAT → 容器 → NAT 回程（两次 NAT，约 5~10% 性能损失）
host 模式：请求 → 直接到容器（无 NAT）
```

**⚠️ `host` 模式的代价**：**端口冲突**（容器直接用宿主机端口，不能映射）。

### 2.8 数据卷

**为什么需要数据卷**：

```
容器删除 → 可写层删除 → 数据没了
```

| 类型 | 命令 | 存储位置 | 适用 |
|---|---|---|---|
| **匿名卷** | `-v /data` | `/var/lib/docker/volumes/<随机>` | 临时（几乎不用） |
| **命名卷** | `-v mydata:/data` | `/var/lib/docker/volumes/mydata` | **DB 数据（推荐）** |
| **绑定挂载** | `-v /host/path:/data` | 宿主机任意路径 | **配置文件、开发时挂代码** |
| **tmpfs** | `--tmpfs /tmp` | 内存 | 敏感数据、临时文件 |

**`-v` vs `--mount`（推荐后者）**：

```bash
# -v：简短，但「源路径不存在时会自动创建目录」（容易踩坑）
docker run -v /data/mysql:/var/lib/mysql mysql
# 如果 /data/mysql 不存在 → Docker 创建一个空目录 → MySQL 初始化失败/数据丢失

# --mount：冗长，但「源路径不存在直接报错」（更安全）
docker run --mount type=bind,source=/data/mysql,target=/var/lib/mysql mysql
```

**⚠️ 命名卷 vs 绑定挂载的选择**：

| 维度 | 命名卷 | 绑定挂载 |
|---|---|---|
| **管理** | Docker 管理（`docker volume ls`） | 自己管理 |
| **性能（Mac/Win）** | **快**（在 VM 内） | **慢**（跨文件系统同步） |
| **备份** | `docker run --rm -v vol:/d -v $PWD:/b alpine tar czf /b/x.tgz /d` | 直接 `tar` |
| **适用** | **生产数据** | **开发时挂代码 / 挂配置** |

**⚠️ MySQL 用绑定挂载的经典事故**：

```bash
# 宿主机目录是空的 → 挂载后容器内 /var/lib/mysql 也空了 → MySQL 重新初始化
# 但如果宿主机目录「有权限问题」→ MySQL 启动失败
docker run -v /data/mysql:/var/lib/mysql mysql
# 需要：chown 999:999 /data/mysql（mysql 用户的 UID）
```

### 2.9 资源限制

```bash
docker run -d \
  --cpus=2 \                          # 最多 2 核（等价 --cpu-quota）
  --memory=2g \                       # 内存硬限制（超过 → OOMKilled）
  --memory-swap=2g \                  # swap 上限（= memory 表示禁用 swap）
  --memory-reservation=1g \           # 软限制（内存紧张时才生效）
  --pids-limit=200 \                  # 最多 200 个进程（防 fork 炸弹）
  --blkio-weight=500 \                # IO 权重
  myapp
```

**`--memory` 与 `--memory-swap` 的关系**：

| `--memory` | `--memory-swap` | 效果 |
|---|---|---|
| 2g | 未设置 | swap = 2g（总共可用 4g） |
| 2g | 2g | **禁用 swap**（总内存 2g） |
| 2g | 4g | 可用 2g 内存 + 2g swap |
| 2g | -1 | swap 无限制 |

**⚠️ 生产建议**：**`--memory-swap` 设为与 `--memory` 相同（禁用 swap）**——**Redis/MySQL 用 swap 会导致延迟暴涨**（第 3 章）。

### 2.10 容器健康检查

```dockerfile
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s --retries=3 \
  CMD curl -f http://localhost:8080/actuator/health || exit 1
```

| 参数 | 含义 |
|---|---|
| `--interval` | 检查间隔（默认 30s） |
| `--timeout` | 单次检查超时（默认 30s） |
| `--start-period` | **启动宽限期**（期间失败不计入 `retries`） |
| `--retries` | 连续失败几次标记为 unhealthy |

**⚠️ 没有 `HEALTHCHECK` 的后果**：**容器「进程还在」但「服务已死」→ Docker 认为它健康 → 流量继续打进来 → 502**。

**`start-period` 的重要性**：**Java 应用启动要 30~60 秒**，没有宽限期 → 启动期间被判定 unhealthy → 被重启 → **永远起不来**。

### 2.11 容器退出码

| 退出码 | 含义 | 常见原因 |
|---|---|---|
| **0** | 正常退出 | 进程结束 |
| **1** | 应用错误 | 异常退出 |
| **125** | Docker 自身错误 | 命令参数错 |
| **126** | 命令不可执行 | 权限/格式问题 |
| **127** | 命令不存在 | `ENTRYPOINT` 写错 |
| **137** | **SIGKILL（128+9）** | **`OOMKilled` 或 `docker kill`** |
| **143** | SIGTERM（128+15） | `docker stop` 优雅停止 |

**排查 `137`**：

```bash
docker inspect <container> --format '{{.State.OOMKilled}}'
# true → 内存超限
# false → 被手动 kill / 或 --stop-timeout 超时后 SIGKILL
```

---

## 3. 正确用法

### 3.1 生产级 Dockerfile（Spring Boot）

```dockerfile
# ─────────── 阶段 1：依赖预下载 ───────────
FROM maven:3.9-eclipse-temurin-17 AS deps
WORKDIR /build
COPY pom.xml .
RUN --mount=type=cache,target=/root/.m2 \
    mvn -B dependency:go-offline

# ─────────── 阶段 2：编译打包 ───────────
FROM deps AS builder
COPY src ./src
RUN --mount=type=cache,target=/root/.m2 \
    mvn -B clean package -DskipTests

# ─────────── 阶段 3：分层提取 ───────────
FROM eclipse-temurin:17-jre-alpine AS layers
WORKDIR /extract
COPY --from=builder /build/target/*.jar app.jar
RUN java -Djarmode=layertools -jar app.jar extract

# ─────────── 阶段 4：运行时 ───────────
FROM eclipse-temurin:17-jre-alpine
LABEL maintainer="team@example.com"

# 时区 + 字体（导出 PDF 需要）
RUN apk add --no-cache tzdata fontconfig ttf-dejavu \
 && cp /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
 && echo "Asia/Shanghai" > /etc/timezone \
 && rm -rf /var/cache/apk/*

# 非 root 用户（安全红线）
RUN addgroup -g 1000 app && adduser -u 1000 -G app -D app
WORKDIR /app
RUN mkdir -p /app/logs /app/dumps && chown -R app:app /app

USER app

# 分层复制（改代码只重建最后一层）
COPY --from=layers /extract/dependencies/ ./
COPY --from=layers /extract/spring-boot-loader/ ./
COPY --from=layers /extract/snapshot-dependencies/ ./
COPY --from=layers /extract/application/ ./

EXPOSE 8080

ENV TZ=Asia/Shanghai \
    JAVA_OPTS="-XX:MaxRAMPercentage=60 \
               -XX:MaxMetaspaceSize=256m \
               -Xss512k \
               -XX:MaxDirectMemorySize=256m \
               -XX:+HeapDumpOnOutOfMemoryError \
               -XX:HeapDumpPath=/app/dumps \
               -XX:+UseG1GC \
               -Djava.security.egd=file:/dev/./urandom"

HEALTHCHECK --interval=30s --timeout=3s --start-period=90s --retries=3 \
  CMD wget -qO- http://localhost:8080/actuator/health || exit 1

# exec 形式（能收到 SIGTERM，优雅停机）
ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS org.springframework.boot.loader.launch.JarLauncher"]
```

**关键点说明**：

| 做法 | 原因 |
|---|---|
| **多阶段构建** | 构建工具不进最终镜像 |
| **`--mount=type=cache,target=/root/.m2`** | 缓存 Maven 依赖（**BuildKit 特性**，跨构建复用） |
| **分层提取（`layertools`）** | 依赖和代码分离，改代码只重建最后一层 |
| **非 root 用户** | 容器逃逸后权限受限 |
| **`tzdata` + 时区** | 否则容器里时间是 UTC（日志时间错 8 小时） |
| **`MaxRAMPercentage`** | 让 JVM 感知容器内存 |
| **`HeapDumpOnOutOfMemoryError`** | OOM 时留现场（**挂到卷上，否则容器删了 dump 也没了**） |
| **`HEALTHCHECK`** | 服务假死能被发现 |
| **`exec` 形式** | 能收到 SIGTERM |

### 3.2 优雅停机

```yaml
# Spring Boot
server:
  shutdown: graceful
spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
```

```bash
# 容器停止时给 40 秒（> Spring 的 30 秒）
docker run -d --stop-timeout 40 myapp

# docker-compose
services:
  app:
    stop_grace_period: 40s
```

**优雅停机的完整链路**：

```
docker stop
  → 发送 SIGTERM 给 PID 1
  → Spring Boot 收到 → 停止接收新请求
  → 等待在途请求完成（最多 30 秒）
  → 关闭连接池、MQ 消费者、线程池
  → 进程退出（exit 0）
  → 若 40 秒还没退出 → SIGKILL（exit 137）
```

**⚠️ 必须配合**：**Nginx / K8s 要先「摘流量」再「停容器」**，否则 SIGTERM 后仍有新请求进来。

```yaml
# K8s：preStop 先睡一会儿，等 Endpoints 摘除生效
lifecycle:
  preStop:
    exec:
      command: ["sh", "-c", "sleep 10"]
```

### 3.3 docker-compose 生产模板

```yaml
version: "3.9"

services:
  app:
    build:
      context: .
      dockerfile: Dockerfile
    image: myapp:1.0.0
    container_name: myapp
    restart: unless-stopped
    ports:
      - "8080:8080"
    environment:
      SPRING_PROFILES_ACTIVE: prod
      SPRING_REDIS_HOST: redis
      SPRING_REDIS_PORT: 6379
      SPRING_DATASOURCE_URL: jdbc:mysql://mysql:3306/app?useSSL=false&serverTimezone=Asia/Shanghai
      SPRING_DATASOURCE_USERNAME: app
      SPRING_DATASOURCE_PASSWORD: ${DB_PASSWORD}     # 从 .env 读
    volumes:
      - ./logs:/app/logs
      - ./dumps:/app/dumps
    depends_on:
      mysql:
        condition: service_healthy
      redis:
        condition: service_healthy
    deploy:
      resources:
        limits:
          cpus: "2"
          memory: 2g
    healthcheck:
      test: ["CMD", "wget", "-qO-", "http://localhost:8080/actuator/health"]
      interval: 30s
      timeout: 3s
      start_period: 90s
      retries: 3
    stop_grace_period: 40s
    logging:
      driver: json-file
      options:
        max-size: "100m"
        max-file: "5"

  mysql:
    image: mysql:8.0
    restart: unless-stopped
    environment:
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD}
      MYSQL_DATABASE: app
      MYSQL_USER: app
      MYSQL_PASSWORD: ${DB_PASSWORD}
      TZ: Asia/Shanghai
    volumes:
      - mysql-data:/var/lib/mysql
      - ./init.sql:/docker-entrypoint-initdb.d/init.sql:ro
    command: >
      --character-set-server=utf8mb4
      --collation-server=utf8mb4_0900_ai_ci
      --default-time-zone=+08:00
      --max-connections=500
      --innodb-buffer-pool-size=1G
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "localhost", "-p${MYSQL_ROOT_PASSWORD}"]
      interval: 10s
      timeout: 5s
      retries: 10
      start_period: 30s
    deploy:
      resources:
        limits:
          memory: 2g

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    command: >
      redis-server
      --appendonly yes
      --maxmemory 512mb
      --maxmemory-policy allkeys-lru
      --requirepass ${REDIS_PASSWORD}
    volumes:
      - redis-data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "-a", "${REDIS_PASSWORD}", "ping"]
      interval: 10s
      timeout: 3s
      retries: 5
    deploy:
      resources:
        limits:
          memory: 1g

  nginx:
    image: nginx:1.25-alpine
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/ssl:/etc/nginx/ssl:ro
      - ./static:/data/static:ro
    depends_on:
      - app

volumes:
  mysql-data:
  redis-data:

networks:
  default:
    name: app-net
```

**几个关键细节**：

| 配置 | 作用 |
|---|---|
| **`restart: unless-stopped`** | 崩溃自动重启（但手动 stop 的不重启） |
| **`depends_on: condition: service_healthy`** | **等依赖健康再启动**（不只是「启动」） |
| **`deploy.resources.limits`** | 资源限制（**注意：`docker-compose` 非 Swarm 模式需 `--compatibility`**） |
| **`logging` max-size** | **必须配**，否则日志文件无限增长撑爆磁盘 |
| **`healthcheck`** | 每个服务都要有 |
| **`stop_grace_period`** | 优雅停机 |

### 3.4 镜像瘦身清单

| 手段 | 效果 |
|---|---|
| **多阶段构建** | 800MB → 200MB |
| **`alpine` / `distroless` 基础镜像** | 200MB → 80MB |
| **`RUN` 合并 + 清理缓存** | 省 50~100MB |
| **`.dockerignore`** | 避免把 `.git`、`target`、`node_modules` 打进构建上下文 |
| **分层 jar（`layertools`）** | 不改大小，但**改代码时只传变化的层**（部署快 10 倍） |
| **`jlink` 裁剪 JRE** | 180MB → 60MB |
| **`--no-install-recommends`** | 少装无用依赖 |

`.dockerignore`：

```
.git
.gitignore
target/
*.iml
.idea/
.vscode/
node_modules/
*.log
dumps/
README.md
```

**⚠️ 没有 `.dockerignore` 的后果**：**`COPY . .` 会把 `.git`（几百 MB）和 `target`（几百 MB）全打进构建上下文** → **构建慢、镜像大**。

---

## 4. 版本对照

| 版本 | 关键变化 |
|---|---|
| **Docker 1.13** | 命令重组（`docker container` / `docker image`） |
| **Docker 17.05** | **多阶段构建**（`FROM ... AS builder`） |
| **Docker 17.06** | `HEALTHCHECK` 稳定 |
| **Docker 18.09** | **BuildKit**（`DOCKER_BUILDKIT=1`） |
| **Docker 19.03** | `--gpus` 支持、`docker buildx` |
| **Docker 20.10** | **cgroup v2 支持**、rootless 模式稳定 |
| **Docker 23.0** | BuildKit 成为默认构建器 |
| **Docker 24.0** | 移除 `docker sbom` 实验特性、containerd 镜像存储 |
| **Docker 25.0** | 移除 `docker checkpoint` |
| **JDK 8u191+** | **`UseContainerSupport` 默认开启**（容器内存感知） |
| **JDK 10+** | `-XX:MaxRAMPercentage` 替代 `-XX:MaxRAMFraction` |
| **JDK 11+** | `-Xlog:os+container=trace`（容器信息日志） |
| **JDK 15+** | `jlink` 更成熟（可裁剪 JRE） |
| **Spring Boot 2.3+** | **分层 jar（`layertools`）** |
| **Spring Boot 3.x** | 需 JDK 17+、`JarLauncher` 包名变化 |

**cgroup v2 的影响（重要）**：

```
cgroup v1：内存和 CPU 限制分开管理
cgroup v2：统一层级

⚠️ 老版本 JDK（8u191 之前）+ cgroup v2 → 完全读不到容器限制
⚠️ 某些监控工具（如早期的 Prometheus node_exporter）在 v2 下指标缺失
```

**检查 cgroup 版本**：

```bash
stat -fc %T /sys/fs/cgroup
# cgroup2fs → v2
# tmpfs     → v1
```

**JDK 17 的容器日志**：

```bash
java -Xlog:os+container=trace -version
# [0.001s][info][os,container] Use container support
# [0.001s][info][os,container] Memory Limit is: 2147483648
# [0.001s][info][os,container] CPU Quota is: 200000
```

---

## 5. 对比与选型

### 5.1 容器运行时对比

| 维度 | Docker | containerd | Podman | CRI-O |
|---|---|---|---|---|
| **定位** | 完整平台（CLI + 构建 + 运行） | **K8s 底层运行时** | Docker 替代（无守护进程） | K8s 专用 |
| **守护进程** | 有（`dockerd`） | 有（`containerd`） | **无（rootless）** | 有 |
| **K8s 支持** | 已废弃（1.24+） | **✅ 默认** | ✅ | ✅ |
| **安全性** | 中（root 守护进程） | 中 | **高（rootless）** | 高 |
| **构建镜像** | ✅ `docker build` | ❌（需 BuildKit） | ✅ `podman build` | ❌ |

**为什么 K8s 1.24 移除 Docker**：**Docker 只是「用户友好的封装」，K8s 真正需要的是 `containerd`**。移除 Docker 后，**镜像格式不变**（OCI），**`docker build` 的镜像仍能用**。

### 5.2 基础镜像选型

| 镜像 | 大小 | 特点 | 适用 |
|---|---|---|---|
| `openjdk:17` | 470MB | 完整 Debian | 不推荐（太大） |
| **`eclipse-temurin:17-jre`** | 250MB | 官方推荐（Adoptium） | **通用** |
| **`eclipse-temurin:17-jre-alpine`** | 180MB | Alpine（musl libc） | **推荐** |
| `amazoncorretto:17-alpine` | 190MB | AWS 维护 | AWS 环境 |
| **`gcr.io/distroless/java17`** | 220MB | **无 shell、无包管理器** | **安全要求高** |
| `alpine:3.19` + 手动装 JRE | 120MB | 最小 | 极致瘦身 |

**⚠️ Alpine 的坑**：**用 `musl libc` 而非 `glibc`**。

```
❌ 某些 native 库（如 JNI 依赖的 .so）在 Alpine 上跑不起来
❌ 字体渲染（PDF 导出）在 Alpine 上缺字体 → 中文变方块
❌ DNS 解析行为与 glibc 不同（某些场景解析慢）
```

**修复**：**用 `-alpine` 前先验证「JNI 依赖 / 字体 / DNS」**，否则用 `-jre`（Debian slim）。

### 5.3 数据持久化方案对比

| 方案 | 性能 | 可移植性 | 备份 | 适用 |
|---|---|---|---|---|
| **命名卷** | ★★★★★ | ★★★★ | 需 `docker run --rm` 辅助 | **生产数据** |
| **绑定挂载** | ★★★（Mac/Win 差） | ★★（路径依赖宿主） | 直接 `tar` | **配置/开发** |
| **tmpfs** | ★★★★★ | ★ | 无（内存） | 临时/敏感 |
| **NFS/Ceph** | ★★ | ★★★★★ | 存储层负责 | 多机共享 |

---

## 6. 常见坑

### 6.1 坑一：JVM 按宿主机内存算堆

```dockerfile
ENTRYPOINT ["java", "-jar", "app.jar"]    # ❌ 容器 2g，JVM 按宿主机 64g 算堆
```

**修复**：`-XX:MaxRAMPercentage=60`（JDK 8u191+ 自动感知）。

### 6.2 坑二：`MaxRAMPercentage` 设 100

```dockerfile
-XX:MaxRAMPercentage=100    # ❌ 堆占满 → 非堆内存无处可去 → OOMKilled
```

**修复**：**60~75%**，并显式限制 Metaspace / DirectMemory / 线程栈。

### 6.3 坑三：把 `OOMKilled` 当成 `OutOfMemoryError`

```
容器 exit 137 + OOMKilled=true
    ↓
❌ 去查 Java 堆 dump（根本没有，因为是被 SIGKILL）
✅ 应该查：容器内存 limit、堆外内存、线程数
```

**排查命令**：

```bash
docker inspect <c> --format '{{.State.OOMKilled}}'
docker stats --no-stream
# 看 RSS 是否接近 limit
```

### 6.4 坑四：`ENTRYPOINT` 用 shell 形式导致优雅停机失效

```dockerfile
ENTRYPOINT java -jar app.jar       # ❌ PID 1 是 sh，收不到 SIGTERM
```

**修复**：`ENTRYPOINT ["java", "-jar", "app.jar"]` 或 `ENTRYPOINT exec java -jar app.jar`。

### 6.5 坑五：`RUN` 分开写导致镜像变大

```dockerfile
RUN apt-get update
RUN apt-get install -y curl
RUN rm -rf /var/lib/apt/lists/*
```

**修复**：用 `&&` 合并成一层。

### 6.6 坑六：`COPY . .` 没有 `.dockerignore`

**后果**：**把 `.git`、`target`、`node_modules` 全打进镜像** → 镜像 2GB。

### 6.7 坑七：`COPY` 顺序导致缓存全失效

```dockerfile
COPY . .                    # ❌ 改任何文件都会让后面的层全失效
RUN mvn package
```

**修复**：先 `COPY pom.xml` + `dependency:go-offline`，再 `COPY src`。

### 6.8 坑八：用 `latest` tag

```dockerfile
FROM openjdk:latest          # ❌ 今天和明天可能不是同一个镜像
```

**修复**：**固定版本**（`openjdk:17.0.9-jre-slim`），或用 **digest**（`@sha256:...`）。

### 6.9 坑九：容器内用 `localhost` 访问其他容器

```yaml
SPRING_REDIS_HOST: localhost    # ❌ 容器的 localhost 是容器自己
```

**修复**：**用服务名**（`redis`），并配自定义网络。

### 6.10 坑十：`-v` 挂载空目录导致数据被「重置」

```bash
docker run -v /data/mysql:/var/lib/mysql mysql
# /data/mysql 是空的 → MySQL 在空目录初始化 → 看起来「数据丢了」
```

**修复**：用 `--mount`（源不存在直接报错），或**先确认宿主机目录有数据**。

### 6.11 坑十一：容器时区是 UTC

```
日志时间比北京时间晚 8 小时
```

**修复**：

```dockerfile
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone
```

```yaml
# 或 compose
environment:
  TZ: Asia/Shanghai
volumes:
  - /etc/localtime:/etc/localtime:ro
```

### 6.12 坑十二：日志文件撑爆磁盘

```yaml
# ❌ 默认 json-file 驱动，无大小限制
services:
  app:
    image: myapp
```

**后果**：**`/var/lib/docker/containers/*/*-json.log` 无限增长 → 磁盘满 → 所有容器挂**。

**修复**：

```yaml
logging:
  driver: json-file
  options:
    max-size: "100m"
    max-file: "5"
```

**或全局配置** `/etc/docker/daemon.json`：

```json
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "100m", "max-file": "5" }
}
```

### 6.13 坑十三：容器以 root 运行

```dockerfile
# ❌ 默认 root
FROM eclipse-temurin:17-jre
COPY app.jar /app.jar
ENTRYPOINT ["java", "-jar", "/app.jar"]
```

**后果**：**容器逃逸后直接是宿主机 root**。

**修复**：

```dockerfile
RUN adduser -D -u 1000 app
USER app
```

### 6.14 坑十四：`HEALTHCHECK` 没有 `start-period`

```dockerfile
HEALTHCHECK --interval=10s --retries=3 CMD curl -f localhost:8080/health
# ❌ Java 启动要 60 秒 → 30 秒内 3 次失败 → 被判 unhealthy → 重启
```

**修复**：`--start-period=90s`。

### 6.15 坑十五：`depends_on` 只保证「启动顺序」不保证「就绪」

```yaml
depends_on:
  - mysql           # ❌ mysql 容器「启动」了，但 MySQL 还没 ready
```

**修复**：

```yaml
depends_on:
  mysql:
    condition: service_healthy
```

### 6.16 坑十六：`docker build` 缓存被「时间戳」破坏

```dockerfile
RUN apt-get update && apt-get install -y curl
# 缓存命中 → 用的是「几个月前的 apt 索引」→ 装到旧版本 / 404
```

**修复**：**定期 `--no-cache` 重建基础层**，或用 `--build-arg CACHE_BUST=$(date +%s)`。

### 6.17 坑十七：容器内 `nproc` 返回宿主机核数

```
容器 --cpus=2，但 nproc 返回 32
    ↓
线程池按 32 核创建 → 过度并发 → 上下文切换爆炸
```

**修复**：**显式配置线程池大小**（不要用 `Runtime.availableProcessors()` 的默认值），或用 `-XX:ActiveProcessorCount=2`。

### 6.18 坑十八：`docker cp` 拷出来的文件属主是 root

```bash
docker cp myapp:/app/logs/app.log ./app.log
ls -l app.log
# -rw-r--r-- 1 root root    ← 宿主机上改不了
```

**修复**：**用挂载卷**，或 `chown` 后拷。

### 6.19 坑十九：`docker system prune` 误删数据

```bash
docker system prune -a --volumes    # ❌ 会删掉所有「未使用」的卷（包括 DB 数据）
```

**⚠️ `--volumes` 是危险的**：**「未使用」的卷可能是「容器暂时停止」的卷**。

### 6.20 坑二十：Alpine 上中文乱码

```
PDF 导出中文变方块 / 日志中文乱码
```

**原因**：**Alpine 默认没有中文字体**。

**修复**：

```dockerfile
RUN apk add --no-cache fontconfig ttf-dejavu \
 && mkdir -p /usr/share/fonts/truetype/custom \
 && cp /app/fonts/*.ttf /usr/share/fonts/truetype/custom/ \
 && fc-cache -fv
```

---

## 7. 自测

### Q1：容器和虚拟机的本质区别？

**答**：**VM 虚拟化硬件（每个 VM 有独立内核）**；**容器只是「被 Namespace 隔离 + Cgroups 限制的进程」，共享宿主机内核**。所以容器**秒级启动、MB 级体积**，但**隔离弱**（内核漏洞可逃逸）、**不能跨 OS**。

### Q2：镜像分层为什么能「复用」和「快速构建」？

**答**：**每层是只读的、内容寻址的（按 sha256）**。相同内容的层在不同镜像间共享；构建时**某层及其之前的层没变 → 直接复用缓存**。所以「改代码」只重建「代码之后」的层。

### Q3：为什么 `RUN apt-get update` 和 `install` 必须写在一行？

**答**：**UnionFS 的删除只是「白障标记」，底层文件仍占空间**。分开写 → 索引和安装包留在历史层 → 镜像不减小。**写在一行 → 同一层内删除 → 真正不占空间**。

### Q4：多阶段构建的原理？

**答**：**`FROM ... AS builder` 定义一个「构建阶段」，`COPY --from=builder` 只复制产物**。其他阶段的内容（源码、Maven、.m2）**不进最终镜像**。所以镜像从 800MB 降到 180MB。

### Q5：`CMD` 和 `ENTRYPOINT` 的区别？

**答**：**`ENTRYPOINT` 是「固定的命令」，`CMD` 是「默认参数」**。`docker run image arg` 会**覆盖 `CMD`**，但 `ENTRYPOINT` 保留。**标准用法：`ENTRYPOINT` 写命令，`CMD` 写默认参数**。

### Q6：为什么 `ENTRYPOINT` 要用 exec 形式（JSON 数组）？

**答**：**exec 形式让 java 进程成为 PID 1，能直接收到 `SIGTERM`**，从而优雅停机。shell 形式下 PID 1 是 `/bin/sh`，`SIGTERM` 发给 sh 而 java 收不到 → 10 秒后被 `SIGKILL`。

### Q7：JVM 在容器里为什么会 OOMKilled？

**答**：**JDK 8u191 之前不读 cgroup 限制**，按宿主机内存算 `-Xmx`（如宿主机 64G → 堆 16G），但容器只有 2G → **实际使用超过 cgroup limit → 内核 `SIGKILL`（exit 137，无 Java 异常）**。

### Q8：`MaxRAMPercentage` 为什么不能设 100？

**答**：**堆之外还有 Metaspace、线程栈、直接内存、CodeCache、GC 结构**。堆占 100% → 非堆内存无处分配 → 容器总内存超限 → OOMKilled。**建议 60~75%**。

### Q9：`OOMKilled` 和 `OutOfMemoryError` 怎么区分？

**答**：**`OutOfMemoryError` 是「JVM 堆内分配失败」**（有 Java 异常栈，进程可能还活着）；**`OOMKilled` 是「cgroup 内存超限被内核 SIGKILL」**（exit 137，无异常，`docker inspect` 显示 `OOMKilled: true`）。

### Q10：为什么容器需要数据卷？

**答**：**容器的可写层随容器删除而消失**。数据卷**独立于容器生命周期**，且**性能更好**（绕过 UnionFS 的 CoW）。**DB 数据、日志、上传文件必须用卷**。

### Q11：`-v` 和 `--mount` 的区别？

**答**：**`-v` 在「源路径不存在时会自动创建空目录」**（可能导致「数据被重置」的错觉）；**`--mount` 在源不存在时直接报错**（更安全）。**生产推荐 `--mount`**。

### Q12：默认 `bridge` 网络为什么不能「按容器名访问」？

**答**：**默认 bridge 没有内置 DNS**，只能通过 IP 访问。**自定义网络（`docker network create`）才有内置 DNS**，可以用容器名/服务名互相访问。

### Q13：容器退出码 137 是什么意思？

**答**：**128 + 9 = SIGKILL**。常见原因：**① `OOMKilled`（内存超限）**；② `docker kill`；③ `docker stop` 超时后强制 `SIGKILL`。**用 `docker inspect --format '{{.State.OOMKilled}}'` 区分**。

### Q14：为什么 `HEALTHCHECK` 必须配 `start-period`？

**答**：**Java 应用启动需 30~90 秒**。没有 `start-period` 时，启动期间的失败会计入 `retries` → 容器被判定 unhealthy → 被重启 → **永远起不来（重启循环）**。

### Q15：容器里 `nproc` 返回宿主机核数有什么危害？

**答**：**线程池（如 `ForkJoinPool`、Tomcat、`Executors.newFixedThreadPool`）会按宿主机核数创建线程** → 容器 CPU 受限（`--cpus=2`）但创建 32 个线程 → **上下文切换爆炸、GC 线程过多**。**修复：显式指定线程数，或 `-XX:ActiveProcessorCount=2`**。

---

## 8. 延伸阅读

| 主题 | 去哪看 |
|---|---|
| JVM 内存结构（堆外内存） | 第 6 卷第 2 章 |
| JVM 参数速查 | 第 6 卷第 7 章 |
| OOM 与线上排查 | 第 6 卷第 8 章 |
| Nginx 容器化部署 | **本卷第 8 章** |
| Redis 容器化与持久化 | **本卷第 2 章** |
| K8s 编排（下一层） | —— |
| Docker 官方文档「Best practices for writing Dockerfiles」 | docs.docker.com |
| 《Docker 深入浅出》 | 华为 Docker 实践小组 |

---

## 本章小结

```
三大基石：
  Namespace（看见什么）+ Cgroups（能用多少）+ UnionFS（分层）

镜像：
  每层只读、可复用、CoW
  「不常变的放前面，常变的放后面」→ 缓存命中
  「删除」不减小镜像，除非「同一层内删除」

多阶段构建：
  builder 阶段装编译工具 → 最终阶段只 COPY 产物
  800MB → 180MB

JVM in Container（最容易出事）：
  JDK 8u191+ 自动感知 cgroup
  MaxRAMPercentage 设 60~75（不是 100）
  OOMKilled（exit 137）≠ OutOfMemoryError

网络：
  默认 bridge 无 DNS → 用自定义网络
  容器间用「服务名」访问，不用 localhost

数据：
  容器可写层随容器删除而消失
  DB 数据必须用命名卷
  -v 会「自动创建空目录」，--mount 会报错（更安全）

生产红线：
  非 root 用户
  固定 tag（不用 latest）
  日志 max-size
  HEALTHCHECK + start-period
  stop_grace_period + exec 形式（优雅停机）
```

**下一章**：到这里，**单体的技术栈（Redis、MQ、Nginx、Docker）已经打通**。但**一旦系统拆成几十个服务**，「谁调谁、怎么发现、怎么治理」就成了新问题。**微服务不是「把单体拆小」，而是一整套「分布式系统复杂度」的引入**——**服务发现、配置中心、熔断、链路追踪、网关**，缺一个都会在生产上翻车。

→ [第 10 章 · 微服务概念地图](./10-微服务概念地图.md)