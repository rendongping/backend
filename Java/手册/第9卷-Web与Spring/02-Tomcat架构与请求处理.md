# 第 2 章 · Tomcat 架构与请求处理

> **一句话结论**：Tomcat = **一套嵌套的容器体系（`Server`→`Service`→`Engine`→`Host`→`Context`→`Wrapper`）+ 一套基于 `NIO` 的 `Connector`**。
> **请求路径**：`Acceptor` 接连接 → `Poller` 监听读写 → `Worker` 线程解析 HTTP → `CoyoteAdapter` 转成 Servlet 请求 → 容器逐层路由 → `Wrapper` 里的 `Servlet.service()`。
> **性能三参数**：`maxThreads`（干活的人）、`maxConnections`（能同时挂多少人）、`acceptCount`（排队区）。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. Servlet / Filter 的生命周期 | 本卷第 1 章 |
| 2. NIO 的 `Selector` / `Channel` / `Buffer` | [专题 A 第 5 章](../专题A-工程化与语言进阶/05-Java-IO与NIO.md) |
| 3. 线程池原理 | 第 5 卷第 8 章 |
| 4. 类加载的双亲委派 | 第 6 卷第 1 章 |

---

## 1. 它解决什么问题

### 1.1 一个 Web 容器要做什么

| 职责 | 说明 |
|---|---|
| **监听端口** | 接受 TCP 连接 |
| **解析 HTTP** | 字节流 → 请求对象 |
| **路由** | 按 `Host` / `Context Path` / `URL` 找到 `Servlet` |
| **生命周期** | 启动、停止、重载应用 |
| **类隔离** | 不同应用用不同版本的类 |
| **会话管理** | `HttpSession` |
| **并发** | 线程池 |

**Tomcat 就是这套东西的参考实现（Servlet 容器）**。

### 1.2 为什么不用「一个连接一个线程」

```
10000 个并发连接 × 1 个线程 × 1MB 栈 = 10GB 内存
+ 10000 次上下文切换
```

**NIO 的解法**：**少量线程 + 事件驱动**。

- 1 个 `Acceptor` 线程接连接
- N 个 `Poller` 线程监听 `Selector` 事件
- M 个 `Worker` 线程执行业务

---

## 2. 核心原理

### 2.1 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│ Server（整个 Tomcat 实例，可含多个 Service）                 │
│                                                             │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ Service（一个 Connector 集合 + 一个 Engine）           │  │
│  │                                                       │  │
│  │  ┌─────────────┐        ┌──────────────────────────┐  │  │
│  │  │ Connector   │───────▶│ Engine（虚拟主机容器）    │  │  │
│  │  │ (8080)      │        │                          │  │  │
│  │  │ Acceptor    │        │  ┌────────────────────┐  │  │  │
│  │  │ Poller      │        │  │ Host (localhost)   │  │  │  │
│  │  │ Worker Pool │        │  │                    │  │  │  │
│  │  └─────────────┘        │  │  ┌──────────────┐  │  │  │  │
│  │                         │  │  │ Context (/api)│  │  │  │  │
│  │  ┌─────────────┐        │  │  │              │  │  │  │  │
│  │  │ Connector   │───────▶│  │  │ ┌──────────┐ │  │  │  │  │
│  │  │ (8443 SSL)  │        │  │  │ │ Wrapper  │ │  │  │  │  │
│  │  └─────────────┘        │  │  │ │(Servlet) │ │  │  │  │  │
│  │                         │  │  │ └──────────┘ │  │  │  │  │
│  │                         │  │  └──────────────┘  │  │  │  │
│  │                         │  └────────────────────┘  │  │  │
│  │                         └──────────────────────────┘  │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

**各层职责**：

| 组件 | 职责 | 对应 |
|---|---|---|
| `Server` | 顶层，管理 `Service` 生命周期 | `server.xml` 的 `<Server>` |
| `Service` | 组合 `Connector` + `Engine` | `<Service>` |
| `Connector` | **协议处理**（接收连接、解析 HTTP） | `<Connector port="8080">` |
| `Engine` | **请求路由的顶层**（一个 Service 只有一个） | `<Engine>` |
| `Host` | **虚拟主机**（按域名） | `<Host name="localhost">` |
| `Context` | **Web 应用**（一个 `war` 包 / 一个 `ServletContext`） | `<Context path="/api">` |
| `Wrapper` | **一个 Servlet** | `<Servlet>` |

**层次记忆**：**`Engine` → `Host` → `Context` → `Wrapper` 是「四层容器」，每层都有 `Pipeline` + `Valve`（责任链）**。

### 2.2 `Connector` 的三种实现

| 类型 | 类 | 说明 |
|---|---|---|
| **`NIO`**（默认） | `Http11NioProtocol` | 基于 Java NIO，`Poller` 用 `Selector` |
| `NIO2` | `Http11Nio2Protocol` | 基于 JDK 7 `AsynchronousSocketChannel`（真正的 AIO） |
| `APR` | `Http11AprProtocol` | 基于 `APR`（`OpenSSL` + `epoll`），需装本地库，**已废弃** |

**Tomcat 9+ 默认 `NIO`**，Spring Boot 也是。

### 2.3 `NIO` 的核心组件

```
                    ┌──────────────────────────────────────┐
                    │  Acceptor 线程（1 个）                │
                    │  while(true) {                        │
                    │      socket = serverSocket.accept();  │
                    │      poller.register(socket);         │
                    │  }                                    │
                    └────────────┬─────────────────────────┘
                                 │ 注册
                    ┌────────────▼─────────────────────────┐
                    │  Poller 线程（默认 1~2 个，= CPU 核数/2）│
                    │  selector.select();                   │
                    │  → 有事件 → 分派给 SocketProcessor     │
                    └────────────┬─────────────────────────┘
                                 │
                    ┌────────────▼─────────────────────────┐
                    │  Worker 线程池（maxThreads=200）      │
                    │  执行 SocketProcessor → 解析 → Servlet│
                    └──────────────────────────────────────┘
```

**关键类**：

| 类 | 作用 |
|---|---|
| `NioEndpoint` | `NIO` 端点实现 |
| `Acceptor` | 接受新连接 |
| `Poller` | 用 `Selector` 监听已注册连接的读写事件 |
| `PollerEvent` | 注册/修改事件的任务（队列） |
| `SocketProcessor` | 处理一次读写事件（提交到 Worker 池） |
| `Http11Processor` | **解析 HTTP 报文**（请求行、头、体） |
| `CoyoteAdapter` | **把 Coyote 的 `Request` 转成 Servlet 的 `HttpServletRequest`** |

**一次请求的线程流转**：

```
① 客户端 connect → 内核 accept 队列
② Acceptor 线程 accept() → NioChannel → 注册到 Poller 的队列
③ Poller 线程处理队列 → channel.register(selector, OP_READ)
④ 客户端发数据 → selector 返回 OP_READ
⑤ Poller 创建 SocketProcessor → 提交到 Worker 线程池
⑥ Worker 线程：Http11Processor 解析 → CoyoteAdapter 适配
   → Engine/Host/Context/Wrapper → Servlet.service()
⑦ Worker 线程写响应 → 归还池
```

**关键点**：**业务代码（`Servlet.service()`）在 Worker 线程里执行**，`Acceptor` / `Poller` 线程只做 IO 事件。

### 2.4 容器责任链：`Pipeline` 与 `Valve`

**每一层容器（`Engine` / `Host` / `Context` / `Wrapper`）都有一个 `Pipeline`，`Pipeline` 里是一串 `Valve`**。

```
请求 → Engine.Pipeline
         → Valve1（如 AccessLogValve）
         → Valve2
         → StandardEngineValve（负责选 Host）
              → Host.Pipeline
                   → StandardHostValve（负责选 Context）
                        → Context.Pipeline
                             → StandardContextValve（负责选 Wrapper）
                                  → Wrapper.Pipeline
                                       → StandardWrapperValve
                                            → FilterChain
                                                 → Servlet.service()
```

**`Valve` 的调用方式**：

```java
public interface Valve {
    void invoke(Request request, Response response) throws IOException, ServletException;
}

// StandardEngineValve
public final void invoke(Request request, Response response) {
    Host host = request.getHost();      // 已经由 Mapper 选好
    host.getPipeline().getFirst().invoke(request, response);   // 下一层
}
```

**这就是「四层容器」的实现方式**：**每层 `Valve` 的最后一环负责「选下一层」**。

### 2.5 `Mapper`：URL 到 `Wrapper` 的映射

`Mapper` 是 Tomcat 的**路由表**，把 `(host, uri)` 映射到 `(host, context, wrapper)`。

**匹配规则（按优先级）**：

| 规则 | 示例 |
|---|---|
| **精确匹配** | `/api/user/list` → `/api` + `/user/list` |
| **最长前缀匹配** | `/api/*` |
| **扩展名匹配** | `*.jsp` |
| **默认匹配** | `/`（DefaultServlet） |

**注意**：Tomcat 的 `Mapper` 只负责 **`Context Path` 的切分**，`Context` 内部的 URL 映射（`/user/list` → `UserController.list`）是 **Spring MVC 的 `HandlerMapping`** 做的。

**两层映射**：

```
URL: /api/user/1

① Tomcat Mapper：切出 contextPath = /api，pathInfo = /user/1
② Spring DispatcherServlet：在 /api 这个 Context 里，
   由 RequestMappingHandlerMapping 匹配 /user/{id}
```

### 2.6 线程池参数

```yaml
server:
  tomcat:
    threads:
      max: 200            # maxThreads：最大工作线程
      min-spare: 10       # minSpareThreads：最小空闲
    max-connections: 8192 # 最大连接数（含 keep-alive 空闲）
    accept-count: 100     # 等待队列长度（backlog）
    connection-timeout: 20s
```

**三个参数的关系**：

```
新连接到达
   ↓
当前连接数 < maxConnections ?
   ├── 是 → 接受（可能只是 keep-alive 空闲，不占线程）
   └── 否 → 进入 acceptCount 队列
              ├── 队列未满 → 等待
              └── 队列满 → 拒绝（RST / Connection refused）

有数据要处理
   ↓
有空闲 Worker 线程？
   ├── 是 → 处理
   └── 否 → 排队等 Worker（此时连接已建立，客户端感知为"慢"）
```

**关键区分**：

| 参数 | 满了会怎样 |
|---|---|
| `maxThreads` 满 | 请求**排队**（客户端超时） |
| `maxConnections` 满 | 连接**排队**在 `acceptCount` |
| `acceptCount` 满 | 连接被**拒绝**（`Connection refused`） |

**典型比例**：

- **CPU 密集型**：`maxThreads ≈ CPU 核数 + 1`
- **IO 密集型**：`maxThreads ≈ CPU 核数 × (1 + 等待时间/计算时间)`
- **`maxConnections`**：`4~8 × maxThreads`（因为有大量 keep-alive 空闲连接）
- **`acceptCount`**：`maxThreads` 的 1/2 ~ 1（不要太大，否则排队时间太长反而更糟）

**Spring Boot 默认**：

| 参数 | 默认值 |
|---|---|
| `maxThreads` | 200 |
| `minSpareThreads` | 10 |
| `maxConnections` | **8192** |
| `acceptCount` | **100** |
| `connectionTimeout` | 20s（Boot 2.x 是 20s） |

### 2.7 类加载器与热部署

```
Bootstrap ClassLoader
   ↓
Extension / Platform ClassLoader
   ↓
System (Application) ClassLoader
   ↓
┌──────────────────────────────────────────────────┐
│ Common ClassLoader（$CATALINA_HOME/lib）         │
│   ↓                                              │
│ Catalina ClassLoader（Tomcat 自身）              │
│   ↓                                              │
│ Shared ClassLoader（所有 webapp 共享，已废弃）    │
│   ↓                                              │
│ Webapp ClassLoader（每个 Context 一个）          │
└──────────────────────────────────────────────────┘
```

**`WebappClassLoader` 的「破坏双亲委派」**：

```java
// WebappClassLoaderBase.loadClass
public Class<?> loadClass(String name, boolean resolve) {
    // ① 先查本地缓存
    // ② 先查 JVM 的（JDK 类，如 java.*）
    // ③ 先查 WEB-INF/classes 和 WEB-INF/lib ← 这里！先于父加载器
    // ④ 再委派给父加载器

    // 注意：javax.servlet.* / jakarta.servlet.* 除外（必须由容器加载）
}
```

**为什么要破坏**：

- 应用自己的类（如 `spring-core`）**优先用应用内的版本**，避免和 Tomcat 的冲突
- 但 **Servlet API 必须用容器的**（否则容器认不出 `HttpServlet`）

**热部署（热加载）**：

```
Tomcat 检测到 WEB-INF/classes 或 WEB-INF/lib 变化
   ↓
① 停止 Context（调用 Listener.contextDestroyed、Servlet.destroy）
   ↓
② 丢弃旧的 WebappClassLoader（连同所有类、静态变量、线程）
   ↓
③ 新建 WebappClassLoader
   ↓
④ 重新加载类、初始化 Servlet
```

**热部署的内存泄漏**：

| 泄漏源 | 原因 |
|---|---|
| **`ThreadLocal`** | 线程是容器的，`ThreadLocal` 的 `Entry` 持有应用的 `Class` |
| **JDBC 驱动** | `DriverManager` 是 Bootstrap 加载的，注册的驱动持有应用类 |
| **`Thread`** | 应用自己 `new Thread()` 未停止 |
| **`Timer`** | 定时器线程未取消 |
| **`ShutdownHook`** | 未移除 |

**修复**：

```java
@PreDestroy
public void cleanup() {
    // ① 关闭线程池
    executor.shutdownNow();
    // ② 注销 JDBC 驱动
    Enumeration<Driver> drivers = DriverManager.getDrivers();
    while (drivers.hasMoreElements()) {
        Driver d = drivers.nextElement();
        if (d.getClass().getClassLoader() == getClass().getClassLoader()) {
            DriverManager.deregisterDriver(d);
        }
    }
    // ③ 清理 ThreadLocal
    myThreadLocal.remove();
    // ④ 注销 MBean
}
```

**结论**：**生产不要用 Tomcat 的热部署**，用「滚动发布 / 蓝绿部署」。

### 2.8 Spring Boot 内嵌 Tomcat 的启动

```java
// ServletWebServerApplicationContext.onRefresh()
protected void onRefresh() {
    super.onRefresh();
    createWebServer();   // ① 创建 WebServer
}

private void createWebServer() {
    ServletWebServerFactory factory = getWebServerFactory();   // ② 拿到 TomcatServletWebServerFactory
    this.webServer = factory.getWebServer(getSelfInitializer());  // ③ 创建 Tomcat
    getBeanFactory().registerSingleton("webServerGracefulShutdown",
            new WebServerGracefulShutdownLifecycle(this.webServer));
    initPropertySources();
}
```

**`TomcatServletWebServerFactory.getWebServer()` 做的事**：

```
① new Tomcat()
② tomcat.setBaseDir(临时目录)
③ 创建 Connector（端口、协议）
④ tomcat.getHost().setAppBase(...)
⑤ 创建 Context（TomcatEmbeddedContext）
⑥ 注册 DispatcherServlet（通过 ServletContextInitializer）
⑦ 注册 Filter（通过 ServletContextInitializer）
⑧ 启动 Tomcat（tomcat.start()）
```

**`DispatcherServlet` 是怎么注册的**：

```java
// DispatcherServletAutoConfiguration
@Bean(name = DispatcherServletAutoConfiguration.DEFAULT_DISPATCHER_SERVLET_REGISTRATION_BEAN_NAME)
public DispatcherServletRegistrationBean dispatcherServletRegistration(
        DispatcherServlet dispatcherServlet, WebMvcProperties webMvcProperties) {
    DispatcherServletRegistrationBean registration =
            new DispatcherServletRegistrationBean(dispatcherServlet, "/");
    registration.setLoadOnStartup(webMvcProperties.getServlet().getLoadOnStartup());
    return registration;
}
```

**关键**：**`DispatcherServlet` 映射到 `/`**（不是 `/*`），所以：

- `/` 的 `Servlet` 是 `DispatcherServlet`（Spring MVC）
- `/static/**` 由 `ResourceHttpRequestHandler` 处理（Spring MVC 内部）
- **`DefaultServlet` 不会被使用**（除非配了 `spring.mvc.static-path-pattern`）

### 2.9 优雅停机

**问题**：`kill -9` 或 `kill`（SIGTERM）时，正在处理的请求被中断。

**Spring Boot 2.3+ 的优雅停机**：

```yaml
server:
  shutdown: graceful          # 开启优雅停机
spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
```

**流程**：

```
① 收到 SIGTERM
② 停止接受新请求（Connector.pause()）
③ 等待正在处理的请求完成（最多 timeout-per-shutdown-phase）
④ 关闭 Tomcat
⑤ 销毁 Spring 容器（@PreDestroy）
⑥ 关闭连接池、线程池
```

**注意**：

- **`kill -9` 无法优雅停机**（SIGKILL 不可捕获）
- **K8s 的 `preStop` hook** 要配合：

```yaml
lifecycle:
  preStop:
    exec:
      command: ["sh", "-c", "sleep 5"]   # 等 Endpoint 摘除
```

**顺序**：**先从负载均衡摘除 → 再 SIGTERM**。否则新请求还会打进来。

### 2.10 访问日志

```yaml
server:
  tomcat:
    accesslog:
      enabled: true
      directory: /data/logs
      prefix: access
      suffix: .log
      pattern: '%h %l %u %t "%r" %s %b %D %{X-Request-Id}i'
      rotate: true
```

**`pattern` 常用占位**：

| 占位 | 含义 |
|---|---|
| `%h` | 远程 IP |
| `%t` | 时间 |
| `%r` | 请求行 |
| `%s` | 状态码 |
| `%b` | 响应字节数 |
| **`%D`** | **处理耗时（毫秒）** |
| `%T` | 处理耗时（秒） |
| `%{X-Request-Id}i` | 请求头 |

### 2.11 性能调优清单

| 项 | 建议 |
|---|---|
| **`maxThreads`** | 按压测结果调，不要盲目调大（线程多了上下文切换开销大） |
| **`maxConnections`** | `4~8 × maxThreads` |
| **`acceptCount`** | `maxThreads` 的 1/2 ~ 1 |
| **`connectionTimeout`** | 20s（默认）；内网可短 |
| **`keepAliveTimeout`** | 与 Nginx 的 `keepalive_timeout` 对齐（如 60s） |
| **`maxKeepAliveRequests`** | 100~200（太小浪费建连，太大占连接） |
| **`compression`** | `on`，`compressibleMimeType` 包含 `application/json` |
| **`maxHttpHeaderSize`** | 8KB（默认）；大 Cookie 要调大 |
| **`maxSwallowSize`** | 2MB（默认）；上传大文件要调 |
| **`URIEncoding`** | `UTF-8` |
| **`enableLookups`** | `false`（避免 DNS 反查） |
| **`useSendfile`** | `true`（静态文件零拷贝） |
| **`processorCache`** | 200（复用 `Http11Processor`） |

**压测建议**：

```bash
# wrk
wrk -t8 -c200 -d60s --latency http://localhost:8080/api/test

# JMeter / Gatling
```

**看什么**：

- **TPS**：每秒请求数
- **P99 延迟**：不要只看平均
- **错误率**：`Connection refused` / 超时
- **线程池 `active`**：是否打满

---

## 3. 正确用法

### 3.1 生产配置模板

```yaml
server:
  port: 8080
  shutdown: graceful
  tomcat:
    uri-encoding: UTF-8
    threads:
      max: 200
      min-spare: 20
    max-connections: 8192
    accept-count: 200
    connection-timeout: 20s
    keep-alive-timeout: 60s
    max-keep-alive-requests: 200
    max-http-form-post-size: 2MB
    max-swallow-size: 10MB
    max-http-header-size: 16KB
    accesslog:
      enabled: true
      directory: /data/logs
      prefix: access
      suffix: .log
      pattern: '%h %t "%r" %s %b %D %{X-Request-Id}i'
      rotate: true
    compression:
      enabled: true
      mime-types: application/json,application/xml,text/html,text/plain
      min-response-size: 2048
  servlet:
    encoding:
      charset: UTF-8
      enabled: true
      force: true
    session:
      timeout: 30m
      cookie:
        http-only: true
        secure: true
        same-site: lax

spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
```

### 3.2 自定义 `Valve`（不常用但有用）

```java
@Component
public class RequestIdValve extends ValveBase {
    @Override
    public void invoke(Request request, Response response) throws IOException, ServletException {
        String requestId = request.getHeader("X-Request-Id");
        if (requestId == null) {
            requestId = UUID.randomUUID().toString().replace("-", "");
        }
        MDC.put("requestId", requestId);
        try {
            getNext().invoke(request, response);
        } finally {
            MDC.remove("requestId");
        }
    }
}
```

**注册**：

```java
@Bean
public WebServerFactoryCustomizer<TomcatServletWebServerFactory> valveCustomizer(
        RequestIdValve valve) {
    return factory -> factory.addContextCustomizers(context ->
            context.getPipeline().addValve(valve));
}
```

### 3.3 切换为 `Undertow` / `Jetty`

```xml
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-web</artifactId>
    <exclusions>
        <exclusion>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-tomcat</artifactId>
        </exclusion>
    </exclusions>
</dependency>
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-undertow</artifactId>
</dependency>
```

**对比**：

| | Tomcat | Undertow | Jetty |
|---|---|---|---|
| 默认 | ✅ Spring Boot | ❌ | ❌ |
| 内存占用 | 中 | **低** | 低 |
| 性能 | 好 | **略好** | 好 |
| 生态/文档 | **最全** | 中 | 中 |
| 虚拟线程支持 | ✅（Boot 3.2+） | 部分 | 部分 |
| 建议 | **默认用 Tomcat** | 追求低内存 | 嵌入式场景 |

### 3.4 虚拟线程（JDK 21 + Boot 3.2+）

```yaml
spring:
  threads:
    virtual:
      enabled: true
```

**效果**：Tomcat 的 `Worker` 线程池被替换成虚拟线程（每个请求一个虚拟线程）。

**注意**：

- **`synchronized` 块会 pin 住载体线程**（JDK 21 的限制，JDK 24 已修复）
- **`ThreadLocal` 仍然有效**，但要注意内存（虚拟线程数量巨大）
- **`maxThreads` 失效**（虚拟线程不受限）

**适用**：**IO 密集型**（大量 RPC、DB 调用）。**CPU 密集型无收益**。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Tomcat 7 | Servlet 3.0 |
| Tomcat 8 | Servlet 3.1，默认 NIO |
| Tomcat 8.5 | HTTP/2 支持 |
| Tomcat 9 | Servlet 4.0（`javax.servlet`） |
| **Tomcat 10** | **`jakarta.servlet`**（包名迁移） |
| Tomcat 10.1 | Servlet 6.0 |
| Tomcat 11 | Servlet 6.1（`jakarta.*` 继续） |

**Spring Boot 对应**：

| Boot | Tomcat | Servlet 包 |
|---|---|---|
| 2.7 | 9.0 | `javax.servlet` |
| **3.0+** | **10.1** | **`jakarta.servlet`** |

---

## 5. 对比与选型

### 5.1 Tomcat vs Undertow vs Jetty vs Netty

| | Tomcat | Undertow | Jetty | Netty |
|---|---|---|---|---|
| 规范 | Servlet | Servlet | Servlet | **无（自研）** |
| 模型 | NIO + 线程池 | XNIO | NIO | Reactor |
| 内存 | 中 | 低 | 低 | **最低** |
| 上手 | **最容易** | 易 | 易 | **陡峭** |
| 适合 | **通用 Web** | 高并发低内存 | 嵌入式 | **RPC / 网关** |

### 5.2 同步 vs 异步 vs 响应式

| | 同步（默认） | 异步 Servlet | WebFlux |
|---|---|---|---|
| 线程模型 | 一请求一线程 | 业务线程池 | 事件循环 |
| 编程 | 简单 | 中 | **难** |
| 吞吐 | 中 | 高 | **最高** |
| 适合 | **绝大多数** | 慢接口 | 高并发 IO |

**建议**：**默认同步**。只有压测证明 Tomcat 线程是瓶颈（`active` 长期接近 `maxThreads`）才考虑异步/响应式。

---

## 6. 常见坑

### 6.1 坑一：`maxThreads` 调太大

**现象**：TPS 不升反降。

**原因**：线程数超过 CPU 核数后，**上下文切换开销 > 并行收益**。200 个线程争抢 8 个核 → 大量时间在切换。

**修复**：**按压测结果调**，通常 200 足够（因为瓶颈在 DB/下游）。

### 6.2 坑二：`acceptCount` 太小

**现象**：流量高峰大量 `Connection refused`。

**修复**：`acceptCount` 调到 `maxThreads` 的 1/2 ~ 1。但**根本解法是扩容 + 限流**。

### 6.3 坑三：`connectionTimeout` 太长

**现象**：慢客户端占住连接。

**修复**：`connectionTimeout` 20s 足够；内网可更短。

### 6.4 坑四：静态资源走 `DispatcherServlet`

**现象**：静态文件响应慢。

**原因**：`DispatcherServlet` 映射到 `/`，静态资源也走 Spring MVC 的 `ResourceHttpRequestHandler`（虽可用 `sendfile`，但不如 `DefaultServlet`）。

**修复**：

- **生产用 Nginx 托管静态资源**（推荐）
- 或配 `spring.web.resources.cache.cachecontrol.max-age`

### 6.5 坑五：热部署导致 `Metaspace OOM`

**现象**：反复热部署后 `OutOfMemoryError: Metaspace`。

**原因**：`WebappClassLoader` 无法被 GC（`ThreadLocal` / 线程 / 驱动泄漏）。

**修复**：**生产禁用热部署**；开发用 `spring-boot-devtools`（它有自己的重启类加载器，也会泄漏，但开发环境可接受）。

### 6.6 坑六：`X-Forwarded-*` 未处理

**现象**：`request.getScheme()` 返回 `http`（实际是 `https`），重定向到 `http://`。

**修复**：

```yaml
server:
  forward-headers-strategy: framework   # 或 native
```

**`native`**：用 Tomcat 的 `RemoteIpValve`（性能好，但只处理 Tomcat 认识的）。
**`framework`**：用 Spring 的 `ForwardedHeaderFilter`（更通用）。

### 6.7 坑七：Cookie `Secure` 在 HTTP 下丢失

**现象**：本地开发时 Cookie 不生效。

**原因**：`server.servlet.session.cookie.secure=true` 但本地是 HTTP。

**修复**：用 profile 区分。

### 6.8 坑八：优雅停机不生效

**原因**：

- `kill -9`（SIGKILL）
- 没配 `server.shutdown: graceful`
- K8s 的 `terminationGracePeriodSeconds` 太短

**修复**：

```yaml
# K8s
terminationGracePeriodSeconds: 40   # > timeout-per-shutdown-phase
```

### 6.9 坑九：`session` 在重启后丢失

**原因**：Session 存内存。

**修复**：`spring-session-data-redis`。

### 6.10 坑十：`maxHttpHeaderSize` 太小

**现象**：`400 Bad Request`（`Request header is too large`）。

**原因**：JWT 放在 Header 里，太长。

**修复**：`server.max-http-request-header-size: 32KB`；**更好的做法是缩短 JWT**（减少 `claims`）。

### 6.11 坑十一：虚拟线程 + `synchronized`

**现象**：开了虚拟线程后性能没提升甚至下降。

**原因**：JDK 21 的虚拟线程在 `synchronized` 块里会 **pin 住载体线程**（`pinning`）。

**修复**：把 `synchronized` 换成 `ReentrantLock`；JDK 24+ 已解决。

### 6.12 坑十二：`MDC` 在异步线程丢失

**现象**：异步接口的日志没有 `traceId`。

**修复**：用 `TaskDecorator` 复制 `MDC` 上下文（见第 1 章 6.11）。

---

## 7. 自测

### 概念问

1. Tomcat 的四层容器是什么？各自的职责？
2. `Connector` 里 `Acceptor` / `Poller` / `Worker` 分别做什么？
3. `Pipeline` 和 `Valve` 是什么？

### 对比问

4. `maxThreads` / `maxConnections` / `acceptCount` 三者关系？各自满了会怎样？
5. Tomcat 的类加载器为什么「破坏双亲委派」？
6. Tomcat / Undertow / Netty 的选型？

### 场景问

7. 「TPS 上不去，Tomcat `active` 长期接近 `maxThreads`」——怎么排查？
8. 「热部署后 Metaspace OOM」——原因和修复？
9. 「优雅停机时请求被中断」——怎么排查？

### 参考答案要点

1. `Engine`（虚拟主机容器顶层）→ `Host`（虚拟主机）→ `Context`（Web 应用）→ `Wrapper`（单个 Servlet）。
2. `Acceptor` 接受 TCP 连接并注册到 `Poller`；`Poller` 用 `Selector` 监听读写事件并提交任务；`Worker` 线程池执行业务（解析 HTTP + 调用 Servlet）。
3. 每层容器都有一个 `Pipeline`（责任链），`Pipeline` 里是一串 `Valve`（处理节点）；每层最后一个 `Valve` 负责「选下一层容器」。
4. `maxThreads` 满 → 请求排队（客户端超时）；`maxConnections` 满 → 连接排队到 `acceptCount`；`acceptCount` 满 → 拒绝连接。`maxConnections` 通常 4~8 × `maxThreads`（含 keep-alive 空闲）。
5. 让应用自己的类（`spring-core` 等）优先用 `WEB-INF/lib` 里的版本，避免与容器冲突；但 `jakarta.servlet.*` 必须由容器加载。
6. Tomcat 通用、生态最好；Undertow 内存低；Netty 适合 RPC/网关（非 Servlet）。
7. ① 看 `active` / `queue size`；② 看应用日志找慢点（DB、RPC）；③ `jstack` 看线程都在干什么；④ 若确实卡在 IO 等待，考虑异步或增加实例（而非加线程）；⑤ 检查是否有长事务、大查询。
8. `WebappClassLoader` 无法被 GC（`ThreadLocal`、`Thread`、JDBC 驱动泄漏），每次热部署都留一份。修复：禁用热部署，或在 `@PreDestroy` 里清理。
9. ① 确认 `server.shutdown=graceful`；② 确认不是 `kill -9`；③ 确认 K8s `terminationGracePeriodSeconds` > `timeout-per-shutdown-phase`；④ 确认 `preStop` 有 sleep（等 Endpoint 摘除）。

---

## 8. 延伸阅读

- 上一章：HTTP 协议与 Servlet 规范
- 下一章：Spring IoC 容器与 Bean 生命周期
- 《Tomcat 架构解析》
- Tomcat 官方 `server.xml` 文档
- 第 5 卷第 8 章：线程池
- 第 6 卷第 1 章：类加载与双亲委派
- 第 6 卷第 8 章：`jstack` / `arthas` 排查

---

**下一章** → [第 3 章 · Spring IoC 容器与 Bean 生命周期](03-Spring-IoC容器与Bean生命周期.md)