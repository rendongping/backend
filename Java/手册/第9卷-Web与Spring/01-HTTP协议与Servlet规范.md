# 第 1 章 · HTTP 协议与 Servlet 规范

> **一句话结论**：**Tomcat 只认 Servlet，Spring MVC 的 `DispatcherServlet` 就是一个 Servlet**。
> **HTTP 是「纯文本 + 定长/分块」的请求-响应协议**，Servlet 规范把它抽象成 `HttpServletRequest` / `HttpServletResponse`。
> **不懂 Servlet，遇到 404/405/415、文件上传限制、异步超时，就无从下手。**

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. TCP 三次握手、四次挥手 | [专题 B 第 2 章](../专题B-SQL与计算机基础/02-计算机网络.md) |
| 2. 什么是「协议」 | —— |
| 3. Java 的 `InputStream` / `OutputStream` | [专题 A 第 5 章](../专题A-工程化与语言进阶/05-Java-IO与NIO.md) |

---

## 1. 它解决什么问题

### 1.1 没有 HTTP 之前

两台机器要传数据，得自己约定：

- 怎么区分「一条消息」和「下一条消息」？
- 怎么表达「我要取这个资源」vs「我要改这个资源」？
- 怎么表达「成功/失败/需要认证」？
- 怎么携带「我是谁」？

**HTTP 就是这套约定的标准答案**。

### 1.2 没有 Servlet 之前

```java
// 用 Socket 裸写 HTTP 服务器
ServerSocket server = new ServerSocket(8080);
while (true) {
    Socket socket = server.accept();
    new Thread(() -> {
        try (BufferedReader in = new BufferedReader(
                new InputStreamReader(socket.getInputStream()));
             OutputStream out = socket.getOutputStream()) {

            // 自己解析请求行
            String requestLine = in.readLine();          // GET /user/1 HTTP/1.1
            String[] parts = requestLine.split(" ");
            String method = parts[0];
            String uri = parts[1];

            // 自己解析请求头
            String line;
            while (!(line = in.readLine()).isEmpty()) {
                // Host: localhost:8080
            }

            // 自己路由
            if ("GET".equals(method) && uri.startsWith("/user/")) {
                Long id = Long.parseLong(uri.substring(6));
                String body = "{\"id\":" + id + "}";
                out.write(("HTTP/1.1 200 OK\r\n"
                        + "Content-Type: application/json\r\n"
                        + "Content-Length: " + body.getBytes().length + "\r\n"
                        + "\r\n"
                        + body).getBytes());
            }
        } catch (IOException e) { }
    }).start();
}
```

**问题**：

| 问题 | 说明 |
|---|---|
| **协议解析全靠手写** | 分块传输、`Content-Length`、`multipart` 都要自己处理 |
| **一个请求一个线程** | 线程爆炸 |
| **没有生命周期管理** | 启动、停止、热部署全靠自己 |
| **没有安全机制** | 认证、会话、权限 |
| **不可移植** | 换个容器要重写 |

**Servlet 规范解决的就是「HTTP 协议 → Java 对象」的标准化**。

---

## 2. 核心原理

### 2.1 HTTP 报文结构

#### 请求报文

```
POST /api/users?source=web HTTP/1.1\r\n      ← 请求行：方法 SP URI SP 版本 CRLF
Host: example.com\r\n                         ← 请求头
Content-Type: application/json\r\n
Content-Length: 27\r\n
Cookie: JSESSIONID=abc123\r\n
\r\n                                          ← 空行（头部结束）
{"name":"张三","age":18}                      ← 请求体
```

#### 响应报文

```
HTTP/1.1 201 Created\r\n                      ← 状态行：版本 SP 状态码 SP 原因短语 CRLF
Content-Type: application/json\r\n
Content-Length: 24\r\n
Set-Cookie: JSESSIONID=xyz\r\n
\r\n
{"id":1,"name":"张三"}
```

**关键点**：

- **分隔符是 `CRLF`（`\r\n`）**，不是 `\n`
- **头部和体之间是一个空行**（`\r\n\r\n`）
- **`Content-Length` 决定体有多长**；没有它就必须用 `Transfer-Encoding: chunked`

### 2.2 HTTP 方法

| 方法 | 语义 | 幂等 | 安全 | 有请求体 |
|---|---|---|---|---|
| `GET` | 获取资源 | ✅ | ✅ | ❌（规范上不应有） |
| `HEAD` | 获取响应头（无体） | ✅ | ✅ | ❌ |
| `POST` | 创建资源 / 处理 | ❌ | ❌ | ✅ |
| `PUT` | **全量替换**资源 | ✅ | ❌ | ✅ |
| `PATCH` | **部分更新**资源 | ❌（规范上不要求） | ❌ | ✅ |
| `DELETE` | 删除资源 | ✅ | ❌ | 可有 |
| `OPTIONS` | 查询支持的方法 | ✅ | ✅ | ❌ |
| `TRACE` | 回显请求（调试） | ✅ | ✅ | ❌ |

**幂等（Idempotent）**：执行 1 次和执行 N 次，**服务端状态相同**。

**安全（Safe）**：不改变服务端状态（只读）。

**`GET` 和 `POST` 的本质区别**：

| 维度 | `GET` | `POST` |
|---|---|---|
| 参数位置 | URL（query string） | 请求体 |
| 幂等 | ✅ | ❌ |
| 可缓存 | ✅（默认） | ❌（需显式） |
| 可收藏/分享 | ✅ | ❌ |
| 长度限制 | URL 长度（浏览器/服务器） | 无（受 `maxPostSize`） |
| 后退/刷新 | 安全 | 会重新提交 |
| 安全性 | 参数在 URL 里（日志、历史记录） | 相对好（但 HTTP 明文一样能看到） |

**注意**：**`GET` 的长度限制不是 HTTP 协议规定的**，是浏览器和服务器实现的限制：

- IE：2083 字节
- Chrome：8182 字节
- Tomcat：`maxHttpHeaderSize` 默认 8KB（整个请求行 + 头）

### 2.3 状态码

| 段 | 含义 | 常见 |
|---|---|---|
| **`1xx`** | 信息 | `100 Continue`（大请求体预检）、`101 Switching Protocols`（WebSocket） |
| **`2xx`** | 成功 | `200 OK`、`201 Created`、`204 No Content`、`206 Partial Content`（断点续传） |
| **`3xx`** | 重定向 | `301` 永久、`302` 临时、`304 Not Modified`、`307`/`308` 保持方法 |
| **`4xx`** | 客户端错误 | `400`、`401`、`403`、`404`、`405`、`409`、`413`、`415`、`422`、`429` |
| **`5xx`** | 服务端错误 | `500`、`502`、`503`、`504` |

**易混辨析**：

| 对比 | 区别 |
|---|---|
| `301` vs `302` | `301` 永久（浏览器缓存，下次直接跳）；`302` 临时 |
| `302` vs `307` | `302` 可能把 `POST` 改成 `GET`；`307` **严格保持方法和体** |
| `401` vs `403` | `401` **未认证**（没登录/凭证无效）；`403` **已认证但无权限** |
| `400` vs `422` | `400` 语法错误（JSON 都解析不了）；`422` 语法对但语义错（校验失败） |
| `502` vs `504` | `502` 上游返回了非法响应；`504` 上游超时 |
| `413` vs `415` | `413` 体太大；`415` 媒体类型不支持 |

**`304 Not Modified`**：配合 `If-None-Match` / `If-Modified-Since`，**响应无体**。

### 2.4 长连接与 `Keep-Alive`

**HTTP/1.0**：默认短连接（每次请求新建 TCP）。

**HTTP/1.1**：默认长连接。

```
Connection: keep-alive    （1.1 默认，可省略）
Connection: close         （显式关闭）
```

**`Keep-Alive: timeout=5, max=100`**：空闲 5 秒或复用 100 次后关闭。

**问题**：

| 问题 | 说明 |
|---|---|
| **队头阻塞（HOL）** | 一个连接上请求必须串行（HTTP/1.1 的 `Pipeline` 因实现问题被废弃） |
| **连接数限制** | 浏览器对同域名并发 6 个（HTTP/1.1） |
| **空闲连接占用** | 服务端 `maxKeepAliveRequests` 要限制 |

**HTTP/2**：多路复用（一个 TCP 连接并发多个流）、头部压缩（HPACK）、二进制分帧、服务端推送。

**HTTP/3**：基于 QUIC（UDP），解决 TCP 层的队头阻塞。

### 2.5 `Cookie` 与 `Session`

#### `Cookie`

```
Set-Cookie: JSESSIONID=abc123; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=1800
```

| 属性 | 作用 |
|---|---|
| `Domain` | 生效域名（默认当前域名，不含子域） |
| `Path` | 生效路径 |
| `Expires` / `Max-Age` | 过期时间（不设 = 会话 Cookie，关浏览器失效） |
| **`HttpOnly`** | **JS 读不到**（防 XSS 窃取） |
| **`Secure`** | **只在 HTTPS 下发送** |
| **`SameSite`** | `Strict` / `Lax` / `None`（防 CSRF） |

**`SameSite` 的取值**：

| 值 | 行为 |
|---|---|
| `Strict` | 任何跨站请求都不带 Cookie（从外站点链接过来也不带） |
| `Lax`（**Chrome 默认**） | 跨站的 **`GET` 顶级导航**带，其他不带 |
| `None` | 都带（**必须同时 `Secure`**） |

#### `Session`

```
① 浏览器首次请求 → 无 Cookie
② 服务端 new HttpSession() → 生成 sessionId → 存内存
③ 响应 Set-Cookie: JSESSIONID=xxx
④ 后续请求带 Cookie: JSESSIONID=xxx
⑤ 服务端按 sessionId 找到 HttpSession
```

**Session 的问题**：

| 问题 | 说明 |
|---|---|
| **单机内存** | 多实例不共享 |
| **重启丢失** | 除非持久化 |
| **内存膨胀** | 大量 Session 占内存 |
| **`sessionId` 泄露** | 等同于身份泄露（需 `HttpOnly` + HTTPS） |

**分布式 Session 的 4 种方案**：

| 方案 | 原理 | 优缺点 |
|---|---|---|
| **粘性会话** | 负载均衡按 `sessionId` 哈希到固定实例 | 简单；但实例挂了会话丢失、负载不均 |
| **Session 复制** | Tomcat 集群广播 | 网络开销大、不适合大规模 |
| **集中存储** | Redis 存 Session（`spring-session-data-redis`） | **最常用**；多一次网络往返 |
| **无状态 Token** | JWT | 无存储；但无法主动失效 |

### 2.6 Servlet 规范

#### 核心接口

| 接口 | 作用 |
|---|---|
| **`Servlet`** | 处理请求（`init` / `service` / `destroy`） |
| **`ServletConfig`** | Servlet 的初始化参数 |
| **`ServletContext`** | **应用级上下文**（全局唯一，可存属性、拿资源） |
| **`ServletRequest` / `HttpServletRequest`** | 请求 |
| **`ServletResponse` / `HttpServletResponse`** | 响应 |
| **`Filter`** | 过滤器（链式，可改请求/响应） |
| **`FilterChain`** | 过滤器链 |
| **`Listener`** | 事件监听（`ServletContextListener` / `HttpSessionListener` / `ServletRequestListener`） |
| **`HttpSession`** | 会话 |

#### `Servlet` 生命周期

```java
public interface Servlet {
    void init(ServletConfig config) throws ServletException;   // ① 一次
    void service(ServletRequest req, ServletResponse res);      // ② 多次
    void destroy();                                             // ③ 一次
    ServletConfig getServletConfig();
    String getServletInfo();
}
```

```
① 容器启动（或首次请求，取决于 load-on-startup）
   → 反射创建 Servlet 实例（无参构造）
   → 调用 init(ServletConfig)
   → 存入容器（单例！）

② 每次请求
   → 从线程池取线程
   → 调用 service(req, res)

③ 容器关闭
   → 调用 destroy()
   → 丢弃实例
```

**关键**：**Servlet 是单例的**！实例变量不是线程安全的。

#### `HttpServlet` 的分发

```java
public abstract class HttpServlet extends GenericServlet {

    @Override
    public void service(ServletRequest req, ServletResponse res) {
        HttpServletRequest request = (HttpServletRequest) req;
        HttpServletResponse response = (HttpServletResponse) res;
        service(request, response);   // 重载
    }

    protected void service(HttpServletRequest req, HttpServletResponse resp) {
        String method = req.getMethod();

        if ("GET".equals(method)) {
            long lastModified = getLastModified(req);
            if (lastModified == -1) {
                doGet(req, resp);
            } else {
                // 处理 If-Modified-Since → 可能返回 304
            }
        } else if ("HEAD".equals(method)) {
            doHead(req, resp);
        } else if ("POST".equals(method)) {
            doPost(req, resp);
        } else if ("PUT".equals(method)) {
            doPut(req, resp);
        } else if ("DELETE".equals(method)) {
            doDelete(req, resp);
        } else if ("OPTIONS".equals(method)) {
            doOptions(req, resp);
        } else if ("TRACE".equals(method)) {
            doTrace(req, resp);
        } else {
            // 501 Not Implemented
        }
    }

    protected void doGet(HttpServletRequest req, HttpServletResponse resp) {
        // 默认实现：返回 405 Method Not Allowed
    }
}
```

**这就是为什么**：

- 只实现 `doGet`，`POST` 请求会返回 **`405 Method Not Allowed`**
- 只实现 `doPost`，`GET` 请求返回 **`405`**

**这个「405」就是 Spring MVC 里 `@GetMapping` 不匹配 `POST` 的底层来源**。

#### `Filter`

```java
public interface Filter {
    default void init(FilterConfig filterConfig) {}
    void doFilter(ServletRequest request, ServletResponse response, FilterChain chain)
            throws IOException, ServletException;
    default void destroy() {}
}
```

**Filter 链**：

```
请求 → Filter1 → Filter2 → Filter3 → Servlet
       ←        ←        ←         ←
响应
```

```java
public class LogFilter implements Filter {
    @Override
    public void doFilter(ServletRequest req, ServletResponse res, FilterChain chain)
            throws IOException, ServletException {
        long start = System.currentTimeMillis();
        try {
            chain.doFilter(req, res);   // 放行到下一个 Filter / Servlet
        } finally {
            System.out.println("cost=" + (System.currentTimeMillis() - start));
        }
    }
}
```

**关键**：**`chain.doFilter()` 之前是「请求方向」，之后是「响应方向」**。

**`Filter` vs `Interceptor`**：

| | `Filter` | `Interceptor` |
|---|---|---|
| 规范 | **Servlet** | **Spring MVC** |
| 依赖 | 只依赖 Servlet API | 依赖 Spring |
| 执行时机 | 在 `DispatcherServlet` **之前** | 在 `DispatcherServlet` **之内** |
| 可访问 | `HttpServletRequest` / `Response` | 还能访问 `HandlerMethod`（目标方法信息） |
| 能拿到 Bean | 需要 `ApplicationContext` | 天然是 Spring Bean |
| 用途 | 编码、跨域、`XSS`、日志、`WAF` | 鉴权、日志、`HandlerMethod` 相关 |

#### `Listener`

| 监听器 | 事件 |
|---|---|
| `ServletContextListener` | 应用启动/关闭（`contextInitialized` / `contextDestroyed`） |
| `ServletContextAttributeListener` | `ServletContext` 属性变化 |
| `HttpSessionListener` | Session 创建/销毁（**统计在线人数**） |
| `HttpSessionAttributeListener` | Session 属性变化 |
| `ServletRequestListener` | 请求创建/销毁 |
| `ServletRequestAttributeListener` | 请求属性变化 |
| `HttpSessionBindingListener` | 对象被绑定/解绑到 Session |
| `HttpSessionActivationListener` | Session 钝化/活化 |

### 2.7 一次请求的完整链路

```
① 浏览器 → TCP 连接（三次握手）
② 发送 HTTP 请求报文
③ 网卡 → 内核 → Socket 缓冲区
④ Tomcat Acceptor 接收 → Poller 注册读事件
⑤ Poller 检测到可读 → 交给 Worker 线程
⑥ Worker 解析 HTTP 报文 → 生成 Request/Response 对象
⑦ CoyoteAdapter → Engine → Host → Context → Wrapper
⑧ 构造 FilterChain（按 web.xml 或注解顺序）
⑨ Filter1.doFilter → chain.doFilter → Filter2.doFilter → ... → Servlet
⑩ Servlet.service() → doGet/doPost
⑪ 写响应 → 缓冲区 → Socket
⑫ 关闭/复用连接
```

**Spring Boot 里第 ⑨ 步的 `Servlet` 就是 `DispatcherServlet`**。

### 2.8 文件上传（`multipart/form-data`）

**报文格式**：

```
POST /upload HTTP/1.1
Content-Type: multipart/form-data; boundary=----WebKitFormBoundary7MA4YWxkTrZu0gW

------WebKitFormBoundary7MA4YWxkTrZu0gW
Content-Disposition: form-data; name="file"; filename="a.txt"
Content-Type: text/plain

<文件二进制内容>
------WebKitFormBoundary7MA4YWxkTrZu0gW
Content-Disposition: form-data; name="desc"

描述
------WebKitFormBoundary7MA4YWxkTrZu0gW--
```

**关键**：

- `boundary` 是分隔符，**由客户端随机生成**
- 每个 part 有自己的 `Content-Disposition` 和 `Content-Type`
- 结束标记是 `--boundary--`

**Servlet 3.0 的支持**：

```java
@WebServlet("/upload")
@MultipartConfig(
    maxFileSize = 10 * 1024 * 1024,        // 单文件 10MB
    maxRequestSize = 50 * 1024 * 1024,     // 整个请求 50MB
    fileSizeThreshold = 1024 * 1024        // 超过 1MB 写磁盘
)
public class UploadServlet extends HttpServlet {
    @Override
    protected void doPost(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {
        Part part = req.getPart("file");
        String filename = part.getSubmittedFileName();
        part.write("/data/upload/" + filename);
    }
}
```

**Spring Boot 的配置**：

```yaml
spring:
  servlet:
    multipart:
      max-file-size: 10MB          # 单文件
      max-request-size: 50MB       # 整个请求
      file-size-threshold: 1MB     # 超过写临时文件
      location: /tmp/upload        # 临时目录
      enabled: true
```

**常见坑**：

| 现象 | 原因 |
|---|---|
| `MaxUploadSizeExceededException` | 超过 `max-file-size` |
| `The temporary upload location is not valid` | 临时目录被系统清理（`/tmp` 被 `tmpwatch` 删了） |
| 文件名乱码 | 没设 `CharacterEncodingFilter` 或用了 `ISO-8859-1` |
| `getPart` 返回 `null` | 没加 `@MultipartConfig` 或 `multipart` 未启用 |

### 2.9 异步 Servlet

**问题**：同步 Servlet 会**占住 Tomcat 线程直到业务完成**。如果业务里有慢 RPC（3 秒），线程被占 3 秒 → 并发能力骤降。

**Servlet 3.0 的异步支持**：

```java
@WebServlet(urlPatterns = "/async", asyncSupported = true)
public class AsyncServlet extends HttpServlet {
    @Override
    protected void doGet(HttpServletRequest req, HttpServletResponse resp) {
        AsyncContext ctx = req.startAsync();       // ① 开启异步
        ctx.setTimeout(30_000);

        CompletableFuture.runAsync(() -> {
            try {
                String result = slowCall();        // ② 在别的线程做
                ctx.getResponse().getWriter().write(result);
            } catch (Exception e) {
                // 处理
            } finally {
                ctx.complete();                    // ③ 完成，释放 AsyncContext
            }
        });
        // doGet 立即返回 → Tomcat 线程归还池
    }
}
```

**原理**：

```
① req.startAsync()
   → Tomcat 把当前请求标记为异步
   → 当前 Worker 线程归还池（不再阻塞）

② 业务线程处理完 → ctx.complete()
   → Tomcat 重新分配线程写响应

③ 超时（ctx.setTimeout）
   → 触发 AsyncListener.onTimeout()
```

**Spring MVC 的异步**：

```java
// 方式 1：Callable
@GetMapping("/async1")
public Callable<String> async1() {
    return () -> {
        Thread.sleep(3000);
        return "done";
    };
}

// 方式 2：DeferredResult（可跨线程）
@GetMapping("/async2")
public DeferredResult<String> async2() {
    DeferredResult<String> dr = new DeferredResult<>(30_000L);
    executor.execute(() -> {
        dr.setResult("done");
    });
    return dr;
}

// 方式 3：WebAsyncTask（带超时和回调）
@GetMapping("/async3")
public WebAsyncTask<String> async3() {
    return new WebAsyncTask<>(30_000L, () -> {
        Thread.sleep(3000);
        return "done";
    });
}

// 方式 4：响应式（WebFlux）
@GetMapping("/flux")
public Mono<String> flux() {
    return Mono.fromCallable(() -> "done").subscribeOn(Schedulers.boundedElastic());
}
```

**注意**：**异步 Servlet 不减少总耗时**，只是**释放 Tomcat 线程**。真正的并发能力取决于**业务线程池**。

**坑**：**`ThreadLocal` 在异步线程里丢失**（`SecurityContext`、`RequestContextHolder`）。

```java
// 修复：手动传递
SecurityContext ctx = SecurityContextHolder.getContext();
executor.execute(() -> {
    SecurityContextHolder.setContext(ctx);
    try {
        // ...
    } finally {
        SecurityContextHolder.clearContext();
    }
});
```

### 2.10 常见 HTTP 细节

#### `Content-Type` 与 `Accept`

| 头 | 含义 |
|---|---|
| `Content-Type` | **发送方**声明的体格式 |
| `Accept` | **接收方**期望的响应格式 |

```java
@PostMapping(value = "/user",
             consumes = "application/json",      // 对应 Content-Type
             produces = "application/json")      // 对应 Accept
public User create(@RequestBody User user) { ... }
```

**不匹配时**：

- `Content-Type` 不匹配 → **`415 Unsupported Media Type`**
- `Accept` 不匹配 → **`406 Not Acceptable`**

#### `Transfer-Encoding: chunked`

**当服务端不知道响应大小时**（如流式输出），用分块传输：

```
HTTP/1.1 200 OK
Transfer-Encoding: chunked

1a\r\n
{"id":1,"name":"张三"}\r\n
0\r\n
\r\n
```

- 每块前面是**十六进制长度**
- `0\r\n\r\n` 表示结束

**注意**：`Content-Length` 和 `Transfer-Encoding` **不能同时存在**。

#### 缓存控制

| 头 | 作用 |
|---|---|
| `Cache-Control: max-age=3600` | 强缓存 1 小时 |
| `Cache-Control: no-cache` | **可以缓存，但每次要验证** |
| `Cache-Control: no-store` | **完全不缓存** |
| `ETag` / `If-None-Match` | 协商缓存（内容指纹） |
| `Last-Modified` / `If-Modified-Since` | 协商缓存（时间） |

**`no-cache` vs `no-store`**：`no-cache` 是「**每次用前必须验证**」，`no-store` 是「**根本别存**」。

#### CORS（跨域）

```
请求 → 浏览器判断是否跨域（协议+域名+端口任一不同）
   ↓ 跨域且非简单请求
预检请求 OPTIONS /api/user
  Origin: http://localhost:3000
  Access-Control-Request-Method: POST
  Access-Control-Request-Headers: content-type
   ↓ 服务端响应
  Access-Control-Allow-Origin: http://localhost:3000
  Access-Control-Allow-Methods: GET,POST
  Access-Control-Allow-Headers: content-type
  Access-Control-Max-Age: 3600
   ↓ 预检通过
真实请求 POST /api/user
```

**注意**：

- **`Access-Control-Allow-Origin` 不能是 `*` 且同时 `Allow-Credentials: true`**
- **预检请求不带 Cookie**（除非 `Allow-Credentials`）
- `Simple Request`（`GET`/`HEAD`/`POST` + 简单 `Content-Type`）**不触发预检**

---

## 3. 正确用法

### 3.1 自定义 Servlet（Spring Boot）

```java
@WebServlet(urlPatterns = "/custom", loadOnStartup = 1)
public class CustomServlet extends HttpServlet {
    @Override
    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws IOException {
        resp.setContentType("application/json;charset=UTF-8");
        resp.getWriter().write("{\"ok\":true}");
    }
}
```

```java
@SpringBootApplication
@ServletComponentScan   // 扫描 @WebServlet / @WebFilter / @WebListener
public class App { }
```

**或**用 `RegistrationBean`（推荐，可设顺序）：

```java
@Bean
public ServletRegistrationBean<CustomServlet> customServlet() {
    ServletRegistrationBean<CustomServlet> bean =
            new ServletRegistrationBean<>(new CustomServlet(), "/custom");
    bean.setLoadOnStartup(1);
    return bean;
}

@Bean
public FilterRegistrationBean<LogFilter> logFilter() {
    FilterRegistrationBean<LogFilter> bean = new FilterRegistrationBean<>(new LogFilter());
    bean.addUrlPatterns("/*");
    bean.setOrder(Ordered.HIGHEST_PRECEDENCE);
    return bean;
}
```

### 3.2 包装请求/响应

```java
// 场景：读取请求体后还要让后续代码能再读一次
public class CachedBodyHttpServletRequest extends HttpServletRequestWrapper {
    private final byte[] body;

    public CachedBodyHttpServletRequest(HttpServletRequest request) throws IOException {
        super(request);
        this.body = request.getInputStream().readAllBytes();
    }

    @Override
    public ServletInputStream getInputStream() {
        ByteArrayInputStream bais = new ByteArrayInputStream(body);
        return new ServletInputStream() {
            @Override public int read() { return bais.read(); }
            @Override public boolean isFinished() { return bais.available() == 0; }
            @Override public boolean isReady() { return true; }
            @Override public void setReadListener(ReadListener l) { }
        };
    }

    @Override
    public BufferedReader getReader() {
        return new BufferedReader(new InputStreamReader(getInputStream(), StandardCharsets.UTF_8));
    }
}
```

**用途**：请求日志、签名验证、防重放（读一次请求体）。

### 3.3 允许重复读请求体的 Filter

```java
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class RequestBodyCacheFilter implements Filter {
    @Override
    public void doFilter(ServletRequest req, ServletResponse res, FilterChain chain)
            throws IOException, ServletException {
        HttpServletRequest request = (HttpServletRequest) req;
        if ("POST".equalsIgnoreCase(request.getMethod())
                && request.getContentType() != null
                && request.getContentType().contains("application/json")) {
            request = new CachedBodyHttpServletRequest(request);
        }
        chain.doFilter(request, res);
    }
}
```

### 3.4 获取真实客户端 IP

```java
public static String getRealIp(HttpServletRequest request) {
    String[] headers = {
        "X-Forwarded-For", "X-Real-IP", "Proxy-Client-IP",
        "WL-Proxy-Client-IP", "HTTP_CLIENT_IP", "HTTP_X_FORWARDED_FOR"
    };
    for (String h : headers) {
        String ip = request.getHeader(h);
        if (ip != null && !ip.isBlank() && !"unknown".equalsIgnoreCase(ip)) {
            // X-Forwarded-For 可能是逗号分隔的链，取第一个
            int idx = ip.indexOf(',');
            return idx > 0 ? ip.substring(0, idx).trim() : ip.trim();
        }
    }
    return request.getRemoteAddr();
}
```

**注意**：**`X-Forwarded-For` 可被客户端伪造**，只有**可信代理**（Nginx）设置的才可信。生产要配 `server.forward-headers-strategy=framework` 并限制来源。

### 3.5 幂等的 Session 使用

```java
@GetMapping("/cart")
public List<CartItem> cart(HttpSession session) {
    // 不要存大对象
    Long userId = (Long) session.getAttribute("userId");
    return cartService.list(userId);   // 从 DB/Redis 查
}
```

**规范**：

- **Session 只存 `userId` / `tenantId` 等小标识**（< 1KB）
- **业务数据放 Redis 或 DB**
- **敏感操作后 `session.invalidate()`**（改密码、登出）
- **登录后 `session.invalidate()` 再新建**（防会话固定攻击）

### 3.6 生产配置清单

**Tomcat 连接器**：

```yaml
server:
  tomcat:
    threads:
      max: 200                # 最大工作线程
      min-spare: 10           # 最小空闲
    max-connections: 8192     # 最大连接数（含 keep-alive 空闲）
    accept-count: 100         # 等待队列（满了就拒绝）
    connection-timeout: 20s   # 建连超时
    max-http-form-post-size: 2MB
    max-swallow-size: 2MB
  max-http-request-header-size: 16KB
  servlet:
    session:
      timeout: 30m
      cookie:
        http-only: true
        secure: true          # HTTPS 下必须
        same-site: lax
```

**`maxThreads` / `maxConnections` / `acceptCount` 的关系**：

```
连接进来 → 若 maxConnections 未满 → 接受（进入 keep-alive 或工作）
         → 若满 → 进入 acceptCount 队列
         → 队列也满 → 拒绝（Connection refused / 503）

工作线程 maxThreads → 实际并发处理的请求数
```

**典型比例**：`maxConnections = 4~8 × maxThreads`（因为有大量 keep-alive 空闲连接）。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| HTTP/1.0（1996） | 短连接、无 `Host` 头 |
| **HTTP/1.1（1997）** | **长连接、`Host` 头、`chunked`、`Pipeline`** |
| Servlet 2.5 | 需要 `web.xml` |
| **Servlet 3.0（2009）** | **注解（`@WebServlet`）、异步（`AsyncContext`）、`multipart` 内置** |
| Servlet 3.1 | 非阻塞 IO（`ReadListener` / `WriteListener`） |
| HTTP/2（2015） | 多路复用、HPACK、服务端推送 |
| Servlet 4.0 | 支持 HTTP/2（`PushBuilder`） |
| Servlet 5.0 | **`javax.servlet` → `jakarta.servlet`**（Tomcat 10） |
| Servlet 6.0 / Tomcat 10.1 | 移除废弃 API |
| HTTP/3（2022） | QUIC（UDP） |

**升级注意**：**Spring Boot 3.x + Tomcat 10+ 必须把 `javax.servlet` 全改成 `jakarta.servlet`**。

---

## 5. 对比与选型

### 5.1 `Filter` vs `Interceptor` vs `AOP` vs `ControllerAdvice`

| | `Filter` | `Interceptor` | `AOP` | `ControllerAdvice` |
|---|---|---|---|---|
| 层次 | Servlet 容器 | Spring MVC | Spring Bean | Spring MVC |
| 执行时机 | `DispatcherServlet` 前 | `Handler` 执行前后 | 方法调用前后 | 异常/绑定/返回时 |
| 能拿到 `HandlerMethod` | ❌ | ✅ | ✅（`JoinPoint`） | ✅ |
| 能改请求体 | ✅（包装） | ✅（包装） | ❌ | ❌ |
| 能改响应体 | ✅（包装） | ✅（包装） | ✅ | ✅（`ResponseBodyAdvice`） |
| 典型用途 | 编码、跨域、`WAF`、日志 | 鉴权、限流、日志 | 事务、缓存、监控 | 统一异常、统一响应 |

**执行顺序**：

```
Filter.before
  → Interceptor.preHandle
    → AOP.before
      → Controller 方法
    → AOP.after
  → Interceptor.postHandle
→ Interceptor.afterCompletion
Filter.after
```

### 5.2 认证方案对比

| | `Session` | `JWT` | `OAuth2` |
|---|---|---|---|
| 状态 | 有状态（服务端存） | **无状态** | 有状态（授权服务器） |
| 主动失效 | ✅ | ❌ | ✅ |
| 跨域 | 需 CORS + Cookie | 天然支持 | 天然支持 |
| 移动端 | 麻烦（Cookie） | 好 | 好 |
| 大小 | 小（`sessionId`） | **大**（每次带全量 `claims`） | 中 |
| 安全 | `sessionId` 泄露 | **无法撤销** | 标准 |

### 5.3 异步方案对比

| | 同步 | `Callable` | `DeferredResult` | `WebFlux` |
|---|---|---|---|---|
| 线程占用 | 全程占用 | 业务线程池 | 业务线程池 | 事件循环（不占） |
| 编程模型 | 简单 | 简单 | 中 | **响应式（陡峭）** |
| 适合 | 快接口 | 慢但简单 | 跨线程回调 | 高并发 IO 密集 |

---

## 6. 常见坑

### 6.1 坑一：`GET` 请求带中文乱码

**原因**：Tomcat 默认 URI 编码是 `UTF-8`（8.0+），但某些配置下是 `ISO-8859-1`。

**修复**：

```yaml
server:
  tomcat:
    uri-encoding: UTF-8
```

**注意**：**`request.setCharacterEncoding("UTF-8")` 对 `GET` 的 query string 无效**（只对 `POST` 体有效）。`GET` 参数编码由 `Connector` 的 `URIEncoding` 决定。

### 6.2 坑二：`POST` 表单中文乱码

**原因**：Tomcat 默认 `request.setCharacterEncoding` 是 `ISO-8859-1`（Servlet 4.0 之前）。

**修复**：

```yaml
server:
  servlet:
    encoding:
      charset: UTF-8
      enabled: true
      force: true
```

**原理**：Spring Boot 的 `OrderedCharacterEncodingFilter`（`Ordered.HIGHEST_PRECEDENCE`）。

### 6.3 坑三：`Content-Length` 与实际不符

**现象**：响应被截断或挂起。

**原因**：

- 手动设了 `Content-Length` 但实际写多了/少了
- 用了 `Transfer-Encoding: chunked` 又设了 `Content-Length`

**修复**：**不要手动设 `Content-Length`**，让容器算。

### 6.4 坑四：`response.getWriter()` 和 `getOutputStream()` 混用

**现象**：`IllegalStateException: getWriter() has already been called`

**原因**：一个响应只能用其中一个。

### 6.5 坑五：`Filter` 里读了请求体，Controller 读不到

**原因**：`InputStream` 只能读一次。

**修复**：`HttpServletRequestWrapper` 缓存请求体（见 3.2）。

### 6.6 坑六：`@WebFilter` 不生效

**原因**：没加 `@ServletComponentScan`，或 `@WebFilter` 的 `urlPatterns` 写错。

**修复**：用 `FilterRegistrationBean` 显式注册（可控制顺序）。

### 6.7 坑七：文件上传临时目录被清理

**现象**：`The temporary upload location [/tmp/tomcat.xxx/work/Tomcat/localhost/ROOT] is not valid`

**原因**：`/tmp` 被系统定时清理（`tmpwatch` / `systemd-tmpfiles`）。

**修复**：

```yaml
spring:
  servlet:
    multipart:
      location: /data/tmp/upload    # 指定非 /tmp 目录
```

### 6.8 坑八：`maxSwallowSize` 导致连接重置

**现象**：上传大文件超限后，客户端看到 `Connection reset`。

**原因**：Tomcat 默认 `maxSwallowSize=2MB`，超限后不再读取剩余请求体，直接关闭连接。

**修复**：

```yaml
server:
  tomcat:
    max-swallow-size: -1    # 不限（不推荐）或调大
```

### 6.9 坑九：`SameSite=None` 没配 `Secure`

**现象**：跨站请求 Cookie 不发送。

**原因**：Chrome 80+ 要求 `SameSite=None` 必须同时 `Secure`（HTTPS）。

### 6.10 坑十：`X-Forwarded-For` 被伪造

**现象**：限流/风控按 IP 被绕过。

**原因**：客户端可以随便设 `X-Forwarded-For` 头。

**修复**：

- Nginx 用 `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for`（**追加而非覆盖**）
- 应用只信任**最右边**的（由可信代理追加的）IP，或配置可信代理列表
- Spring Boot：`server.forward-headers-strategy=framework`

### 6.11 坑十一：异步请求 `ThreadLocal` 丢失

**现象**：异步线程里 `RequestContextHolder.getRequestAttributes()` 返回 `null`，`SecurityContextHolder` 也是空。

**修复**：

```java
// 方式 1：手动传递
RequestAttributes attrs = RequestContextHolder.getRequestAttributes();
executor.execute(() -> {
    RequestContextHolder.setRequestAttributes(attrs, true);   // true = 可继承
    try { ... } finally { RequestContextHolder.resetRequestAttributes(); }
});

// 方式 2：用 Spring 的 TaskDecorator
@Bean
public TaskDecorator contextCopyingDecorator() {
    return runnable -> {
        RequestAttributes attrs = RequestContextHolder.getRequestAttributes();
        SecurityContext secCtx = SecurityContextHolder.getContext();
        return () -> {
            try {
                RequestContextHolder.setRequestAttributes(attrs, true);
                SecurityContextHolder.setContext(secCtx);
                runnable.run();
            } finally {
                RequestContextHolder.resetRequestAttributes();
                SecurityContextHolder.clearContext();
            }
        };
    };
}
```

**注意**：Spring 6.1+ 提供了 `ContextPropagatingTaskDecorator`。

### 6.12 坑十二：`session.invalidate()` 后继续用

**现象**：`IllegalStateException: getAttribute: Session already invalidated`

**修复**：`invalidate()` 后不要再访问 `session`，直接重定向。

### 6.13 坑十三：`OPTIONS` 请求被拦截器拦住

**现象**：跨域预检失败（`403`）。

**原因**：`Interceptor` 对 `OPTIONS` 也做鉴权。

**修复**：

```java
@Override
public boolean preHandle(HttpServletRequest req, HttpServletResponse resp, Object handler) {
    if (HttpMethod.OPTIONS.matches(req.getMethod())) {
        return true;   // 放行预检
    }
    // 鉴权
}
```

或 Spring 6 的 `CorsFilter` / `WebMvcConfigurer.addCorsMappings`。

### 6.14 坑十四：`HttpServletResponse.sendRedirect` 后继续写

**现象**：响应混乱 / `IllegalStateException`。

**修复**：`return` 掉。

### 6.15 坑十五：`Servlet` 里用实例变量

**现象**：并发下数据串号。

**原因**：**`Servlet` 是单例**。

**修复**：**不要在 `Servlet` 里存请求相关的实例变量**。

---

## 7. 自测

### 概念问

1. HTTP 请求报文的四部分是什么？分隔符是什么？
2. `GET` 和 `POST` 的本质区别？
3. `401` 和 `403` 的区别？
4. `Cookie` 的 `HttpOnly` / `Secure` / `SameSite` 分别防什么？

### 对比问

5. `Filter` 和 `Interceptor` 的区别？
6. `Session` 和 `JWT` 的取舍？
7. 同步 Servlet 和异步 Servlet 的区别？

### 场景问

8. 「登录后 Session 存什么」——设计一个安全的 Session 方案。
9. 「上传大文件报 `Connection reset`」——怎么排查？
10. 「接口 405」——可能的原因有哪些？

### 参考答案要点

1. 请求行（方法 + URI + 版本）、请求头、空行、请求体；分隔符 `CRLF`（`\r\n`），头部结束是 `\r\n\r\n`。
2. `GET` 参数在 URL、幂等、可缓存、可收藏；`POST` 参数在体、非幂等、默认不缓存。
3. `401` 未认证（没登录/凭证无效）；`403` 已认证但无权限。
4. `HttpOnly` 防 XSS 窃取；`Secure` 防明文传输；`SameSite` 防 CSRF。
5. `Filter` 是 Servlet 规范，在 `DispatcherServlet` 之前；`Interceptor` 是 Spring MVC，能拿到 `HandlerMethod`，天然是 Bean。
6. `Session` 可主动失效、体积小，但要集中存储；`JWT` 无状态、跨域友好，但无法撤销、体积大。**内部系统用 Session + Redis，开放 API/移动端用 JWT**。
7. 同步占 Tomcat 线程全程；异步把请求标记为 `async`，Tomcat 线程立即归还，业务线程处理完再写响应。
8. 只存 `userId`、`tenantId`、`loginTime`、`ip`；登录后 `invalidate` 旧 Session 再新建（防会话固定）；Cookie 设 `HttpOnly + Secure + SameSite=Lax`；Session 存 Redis；改密码/登出时 `invalidate`。
9. ① 查 `max-file-size` / `max-request-size` / `maxSwallowSize`；② 查 Nginx 的 `client_max_body_size`；③ 查是否 `MaxUploadSizeExceededException` 被吞；④ 客户端是否收到 `413`。
10. ① 方法不匹配（`@GetMapping` 收到 `POST`）；② `HttpServlet` 没实现对应 `doXxx`；③ `Filter`/`Interceptor` 返回了 405；④ 静态资源处理器拦截；⑤ 网关/代理只允许某些方法。

---

## 8. 延伸阅读

- 上一章：本卷导读
- 下一章：Tomcat 架构与请求处理
- RFC 7230~7235（HTTP/1.1）
- 《HTTP 权威指南》
- Servlet 6.0 规范（JSR 369）
- 第 5 卷第 11 章：`ThreadLocal`（异步上下文丢失）
- 第 6 卷第 1 章：类加载（Tomcat 的 `WebappClassLoader`）

---

**下一章** → [第 2 章 · Tomcat 架构与请求处理](02-Tomcat架构与请求处理.md)