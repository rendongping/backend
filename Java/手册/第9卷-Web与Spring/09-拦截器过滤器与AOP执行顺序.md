# 第 9 章 · 拦截器、过滤器与 AOP 执行顺序

> **一句话结论**：**`Filter` 是 Servlet 规范（Tomcat 调），`Interceptor` 是 Spring MVC 规范（`DispatcherServlet` 调），`AOP` 是 Spring Bean 规范（代理调）**。
> **执行顺序**：`Filter.before` → `Interceptor.preHandle` → `AOP.before` → `Controller` → `AOP.after` → `Interceptor.postHandle` → `Interceptor.afterCompletion` → `Filter.after`。
> **选型口诀**：**跨域 / 编码 / 请求包装 / 全局 traceId → `Filter`；登录校验 / 权限 / 日志 / 防重复提交 → `Interceptor`；业务增强 / 事务 / 缓存 → `AOP`**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `Servlet` / `Filter` / `Listener` 三者的关系 | 本卷第 1 章 |
| 2. `DispatcherServlet.doDispatch` 流程 | 本卷第 6 章 |
| 3. JDK 动态代理与 CGLIB | 本卷第 5 章 |
| 4. `@ControllerAdvice` 与 `@ExceptionHandler` | 本卷第 8 章 |

---

## 1. 它解决什么问题

### 1.1 同一个需求，三种写法

需求：**「打印每个请求的耗时 + 记录当前登录用户 + 判断是否有权限」**。

```java
// ❌ 写法一：每个 Controller 里都写
@GetMapping("/orders")
public Result<?> list(HttpServletRequest req) {
    long start = System.currentTimeMillis();
    try {
        User user = (User) req.getSession().getAttribute("user");
        if (user == null) throw new UnauthorizedException();
        if (!user.hasPermission("order:list")) throw new ForbiddenException();
        // ... 业务
        return Result.ok(...);
    } finally {
        log.info("cost={}", System.currentTimeMillis() - start);
    }
}
```

**问题**：**重复、易漏、侵入业务**。

### 1.2 三种拦截机制的定位

```
┌──────────────────────────────────────────────────────────────┐
│                        Tomcat（Servlet 容器）                 │
│                                                              │
│  ┌────────────────────────────────────────────────────────┐  │
│  │  FilterChain（Servlet 规范，可多层）                    │  │
│  │  ┌──────────────────────────────────────────────────┐  │  │
│  │  │  DispatcherServlet（一个 Servlet）                │  │  │
│  │  │  ┌────────────────────────────────────────────┐  │  │  │
│  │  │  │  HandlerExecutionChain（Interceptor 链）   │  │  │  │
│  │  │  │  ┌──────────────────────────────────────┐  │  │  │  │
│  │  │  │  │  AOP 代理（Bean 级）                  │  │  │  │  │
│  │  │  │  │  ┌────────────────────────────────┐  │  │  │  │  │
│  │  │  │  │  │  Controller 方法               │  │  │  │  │  │
│  │  │  │  │  └────────────────────────────────┘  │  │  │  │  │
│  │  │  │  └──────────────────────────────────────┘  │  │  │  │
│  │  │  └────────────────────────────────────────────┘  │  │  │
│  │  └──────────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

| 维度 | `Filter` | `Interceptor` | `AOP` |
|---|---|---|---|
| **规范** | Servlet（`jakarta.servlet`） | Spring MVC | Spring AOP |
| **调用者** | Tomcat（`ApplicationFilterChain`） | `DispatcherServlet` | 代理对象 |
| **作用对象** | 所有请求（含静态资源） | 只拦截 `Handler`（Controller） | 只拦截 Bean 方法 |
| **能否拿到 `Handler`** | ❌ | ✅（`HandlerMethod`） | ✅（`MethodSignature`） |
| **能否拿到 `ModelAndView`** | ❌ | ✅（`postHandle`） | ❌ |
| **能否拿到方法参数** | ❌ | ❌（需自己解析） | ✅（`ProceedingJoinPoint.getArgs()`） |
| **能否修改请求/响应体** | ✅（`HttpServletRequestWrapper`） | ❌ | ❌ |
| **能否中断请求** | ✅（不调 `chain.doFilter`） | ✅（`preHandle` 返回 `false`） | ✅（不调 `proceed()`） |
| **异常处理** | ✅（自己 try-catch） | ✅（`afterCompletion`） | ✅（`@AfterThrowing`） |
| **典型用途** | 编码、跨域、traceId、请求包装 | 登录、权限、日志、幂等 | 事务、缓存、限流、日志 |

### 1.3 为什么需要三层

```
Filter  → 处理「HTTP 层面」的事（还没进 Spring）
Interceptor → 处理「MVC 层面」的事（已匹配到 Handler，未执行业务）
AOP     → 处理「业务层面」的事（已进入 Service/Controller 方法）
```

**举例**：

- **`ContentCachingRequestWrapper`**（body 可重复读）→ **只能 `Filter`**（要包装 `HttpServletRequest` 传给下游）
- **`@LoginRequired` 注解** → **`Interceptor`**（要拿到 `HandlerMethod` 判断注解）
- **`@Transactional`** → **`AOP`**（要在方法前后开/提交事务）

---

## 2. 核心原理

### 2.1 `Filter` 的加载与执行

**注册方式**（Spring Boot）：

```java
@Configuration
public class FilterConfig {

    // 方式一：FilterRegistrationBean（推荐，可控制顺序和 URL）
    @Bean
    public FilterRegistrationBean<TraceIdFilter> traceIdFilter() {
        FilterRegistrationBean<TraceIdFilter> bean = new FilterRegistrationBean<>();
        bean.setFilter(new TraceIdFilter());
        bean.addUrlPatterns("/*");
        bean.setOrder(Ordered.HIGHEST_PRECEDENCE);
        bean.setName("traceIdFilter");
        return bean;
    }

    // 方式二：@WebFilter + @ServletComponentScan（顺序不可控，不推荐）
    // 方式三：Filter 上加 @Component（顺序由 @Order 控制，但不支持 URL 精确配置）
}
```

**执行链**（`ApplicationFilterChain`）：

```java
public void doFilter(ServletRequest request, ServletResponse response) throws IOException, ServletException {
    if (Globals.IS_SECURITY_ENABLED) {
        // ...
    } else {
        internalDoFilter(request, response);
    }
}

private void internalDoFilter(ServletRequest request, ServletResponse response) throws IOException, ServletException {
    // ★ 递归遍历 filter 数组
    if (this.pos < this.n) {
        ApplicationFilterConfig filterConfig = this.filters[this.pos++];
        Filter filter = filterConfig.getFilter();
        filter.doFilter(request, response, this);   // ★ 传自己，实现链式
        return;
    }
    // ★ 全部 filter 走完 → 调 Servlet
    if (ApplicationDispatcher.WRAP_SAME_OBJECT) {
        lastServicedRequest.set(request);
        lastServicedResponse.set(response);
    }
    servlet.service(request, response);
}
```

**关键**：

- **`chain.doFilter()` 是「放行」**，不调 → 请求终止
- **`chain.doFilter()` 前后的代码** = `before` / `after`
- **顺序由 `order` 决定**（小的先执行）

**标准写法**：

```java
public class TraceIdFilter implements Filter {

    @Override
    public void doFilter(ServletRequest request, ServletResponse response, FilterChain chain)
            throws IOException, ServletException {
        HttpServletRequest req = (HttpServletRequest) request;
        HttpServletResponse resp = (HttpServletResponse) response;

        String traceId = req.getHeader("X-Trace-Id");
        if (!StringUtils.hasText(traceId)) {
            traceId = UUID.randomUUID().toString().replace("-", "");
        }

        MDC.put("traceId", traceId);          // ★ 日志上下文
        resp.setHeader("X-Trace-Id", traceId);

        long start = System.currentTimeMillis();
        try {
            chain.doFilter(request, response);  // ★ 放行
        } finally {
            long cost = System.currentTimeMillis() - start;
            log.info("{} {} {} cost={}ms", req.getMethod(), req.getRequestURI(),
                    resp.getStatus(), cost);
            MDC.clear();                      // ★ 必须清理（线程池复用）
        }
    }
}
```

**坑**：**`MDC.clear()` 必须放 `finally`**。Tomcat 线程池复用线程，不清理 → **traceId 串号**。

### 2.2 `Filter` 的顺序

```java
// 数字小的先执行
@Order(1)  // Filter A
@Order(2)  // Filter B
@Order(3)  // Filter C
```

**执行顺序**：

```
A.before → B.before → C.before → Servlet → C.after → B.after → A.after
```

**即**：**before 正序，after 逆序**（洋葱模型）。

**Spring Boot 内置 Filter 的 order**（参考）：

| Filter | order |
|---|---|
| `OrderedCharacterEncodingFilter` | `Ordered.HIGHEST_PRECEDENCE` |
| `OrderedFormContentFilter` | `-9900` |
| `OrderedRequestContextFilter` | `-105` |
| `HiddenHttpMethodFilter` | `-10000`（默认关闭） |
| `CorsFilter` | `Ordered.HIGHEST_PRECEDENCE`（若配置） |
| `SpringSecurityFilterChain`（`DelegatingFilterProxy`） | `-100` |

**自定义 Filter 建议 `order`**：

```
-1000 ~ -500：编码、CORS、traceId
-500 ~ 0：请求包装（body 缓存）、XSS 过滤
0 ~ 100：业务相关（鉴权前置）
```

### 2.3 `Interceptor` 的注册与执行

```java
@Configuration
public class WebMvcConfig implements WebMvcConfigurer {

    @Autowired
    private AuthInterceptor authInterceptor;

    @Autowired
    private LogInterceptor logInterceptor;

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(logInterceptor)
                .addPathPatterns("/**")
                .excludePathPatterns("/actuator/**", "/error")
                .order(1);

        registry.addInterceptor(authInterceptor)
                .addPathPatterns("/api/**")
                .excludePathPatterns("/api/v1/auth/**", "/api/v1/public/**")
                .order(2);
    }
}
```

**`HandlerInterceptor` 的三个方法**：

```java
public interface HandlerInterceptor {

    /** ① Handler 执行前。返回 false → 中断，后续 Interceptor 和 Handler 都不执行 */
    default boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler)
            throws Exception {
        return true;
    }

    /** ② Handler 执行后，视图渲染前。Handler 抛异常则不执行 */
    default void postHandle(HttpServletRequest request, HttpServletResponse response, Object handler,
            @Nullable ModelAndView modelAndView) throws Exception {
    }

    /** ③ 整个请求完成后（视图渲染后）。Handler 抛异常也会执行 */
    default void afterCompletion(HttpServletRequest request, HttpServletResponse response, Object handler,
            @Nullable Exception ex) throws Exception {
    }
}
```

**执行链**（`DispatcherServlet.doDispatch`）：

```java
try {
    ModelAndView mv = null;
    Exception dispatchException = null;

    try {
        // ★ ① preHandle（正序，任一返回 false 则中断）
        if (!mappedHandler.applyPreHandle(processedRequest, response)) {
            return;
        }

        // ★ ② 执行 Handler（Controller）
        mv = ha.handle(processedRequest, response, mappedHandler.getHandler());

        if (asyncManager.isConcurrentHandlingStarted()) {
            return;
        }
        applyDefaultViewName(processedRequest, mv);

        // ★ ③ postHandle（逆序）
        mappedHandler.applyPostHandle(processedRequest, response, mv);
    } catch (Exception ex) {
        dispatchException = ex;
    } catch (Throwable err) {
        dispatchException = new NestedServletException("Handler dispatch failed", err);
    }

    // ★ ④ 渲染视图 + afterCompletion（逆序）
    processDispatchResult(processedRequest, response, mappedHandler, mv, dispatchException);
} catch (Exception ex) {
    triggerAfterCompletion(processedRequest, response, mappedHandler, ex);
} catch (Throwable err) {
    triggerAfterCompletion(processedRequest, response, mappedHandler,
            new NestedServletException("Handler processing failed", err));
}
```

**`HandlerExecutionChain.applyPreHandle`**：

```java
boolean applyPreHandle(HttpServletRequest request, HttpServletResponse response) throws Exception {
    for (int i = 0; i < this.interceptorList.size(); i++) {
        HandlerInterceptor interceptor = this.interceptorList.get(i);
        if (!interceptor.preHandle(request, response, this.handler)) {
            // ★ 失败 → 回滚已执行的 interceptor 的 afterCompletion
            triggerAfterCompletion(request, response, null);
            return false;
        }
        this.interceptorIndex = i;   // ★ 记录已执行到的位置
    }
    return true;
}

void applyPostHandle(HttpServletRequest request, HttpServletResponse response, @Nullable ModelAndView mv)
        throws Exception {
    // ★ 逆序
    for (int i = this.interceptorList.size() - 1; i >= 0; i--) {
        HandlerInterceptor interceptor = this.interceptorList.get(i);
        interceptor.postHandle(request, response, this.handler, mv);
    }
}

void triggerAfterCompletion(HttpServletRequest request, HttpServletResponse response, @Nullable Exception ex) {
    // ★ 逆序，且只回滚「已执行过 preHandle」的
    for (int i = this.interceptorIndex; i >= 0; i--) {
        HandlerInterceptor interceptor = this.interceptorList.get(i);
        try {
            interceptor.afterCompletion(request, response, this.handler, ex);
        } catch (Throwable ex2) {
            logger.error("HandlerInterceptor.afterCompletion threw exception", ex2);
        }
    }
}
```

**关键**：

- **`preHandle` 正序，`postHandle` / `afterCompletion` 逆序**
- **`preHandle` 返回 `false` → 已执行过的 `afterCompletion` 会被调用**
- **`postHandle` 抛异常 → 后续 `postHandle` 不执行，但 `afterCompletion` 执行**
- **`Handler` 抛异常 → `postHandle` 全部不执行，`afterCompletion` 执行**

**`preHandle` 返回 `false` 时如何响应**：

```java
@Override
public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler)
        throws Exception {
    String token = request.getHeader("Authorization");
    if (!jwtUtil.verify(token)) {
        // ★ 必须自己写响应（DispatcherServlet 认为已处理）
        response.setStatus(HttpStatus.UNAUTHORIZED.value());
        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write("{\"code\":401,\"message\":\"未登录\"}");
        return false;   // ★ 中断
    }
    return true;
}
```

**坑**：**`preHandle` 返回 `false` 但不写响应 → 前端收到空响应**（状态码 200 但 body 空）。

### 2.4 `AsyncHandlerInterceptor`

```java
public interface AsyncHandlerInterceptor extends HandlerInterceptor {

    /** 异步请求开始（Callable / DeferredResult 提交后） */
    default void afterConcurrentHandlingStarted(HttpServletRequest request, HttpServletResponse response,
            Object handler) throws Exception {
    }
}
```

**用途**：**异步请求的 `ThreadLocal` 清理**。

```java
@Override
public void afterConcurrentHandlingStarted(HttpServletRequest request, HttpServletResponse response,
        Object handler) {
    // ★ 异步线程不继承 ThreadLocal，必须手动清理，否则泄漏
    UserContextHolder.clear();
}
```

**执行时机**：

```
preHandle → Handler 返回 Callable
   ↓
afterConcurrentHandlingStarted   ← 主线程退出（不执行 postHandle / afterCompletion）
   ↓
（异步线程执行 Callable）
   ↓
异步线程 dispatch 回 DispatcherServlet
   ↓
preHandle → Handler（拿异步结果）→ postHandle → afterCompletion
```

### 2.5 AOP 的执行位置

```java
// Controller 被 AOP 代理时（如 @Transactional 在 Controller 上，不推荐）
@GetMapping("/orders")
public Result<?> list() { ... }

// 实际调用栈：
// Interceptor.preHandle
//   → 代理.before（@Before）
//     → 目标方法
//   → 代理.after
// Interceptor.postHandle
```

**AOP 在 `Interceptor` 之内**（因为 `Handler` 就是代理对象）。

**AOP 的完整顺序**（`@Around` + `@Before` + `@After` + `@AfterReturning` + `@AfterThrowing`）：

```
@Around 前半段
  → @Before
    → 目标方法
  → @AfterReturning（正常返回）
  → @After（finally）
@Around 后半段（return）
```

**异常时**：

```
@Around 前半段
  → @Before
    → 目标方法（抛异常）
  → @AfterThrowing
  → @After（finally）
@Around 捕获/抛出
```

### 2.6 完整执行顺序图

**正常流程**：

```
① Filter1.doFilter 前
②   Filter2.doFilter 前
③     DispatcherServlet.service
④       Interceptor1.preHandle
⑤         Interceptor2.preHandle
⑥           AOP @Around 前
⑦             AOP @Before
⑧               ★ Controller 方法
⑨             AOP @AfterReturning
⑩           AOP @After（finally）
⑪         AOP @Around 后（return）
⑫         Interceptor2.postHandle
⑬       Interceptor1.postHandle
⑭       视图渲染（render）
⑮       Interceptor2.afterCompletion
⑯     Interceptor1.afterCompletion
⑰   Filter2.doFilter 后
⑱ Filter1.doFilter 后
```

**异常流程**：

```
① Filter1.doFilter 前
②   Filter2.doFilter 前
③     Interceptor1.preHandle
④       Interceptor2.preHandle
⑤         AOP @Before
⑥           ★ Controller 抛异常
⑦         AOP @AfterThrowing
⑧       AOP @After
⑨       ★ ExceptionHandler 处理（@ControllerAdvice）→ 返回 Result
⑩     Interceptor2.postHandle  ← ★ 不执行（异常路径跳过）
⑪   Interceptor1.postHandle    ← ★ 不执行
⑫   Interceptor2.afterCompletion(ex=null)  ← ★ 注意：ex 是 null（异常已被处理）
⑬ Interceptor1.afterCompletion(ex=null)
⑭ Filter2.doFilter 后（catch 不到）
⑮ Filter1.doFilter 后
```

**关键**：**`@ExceptionHandler` 处理完异常后，`afterCompletion` 的 `ex` 参数是 `null`**。

**原因**：`processDispatchResult` 里 `mv != null` 且 `dispatchException` 已被 `processHandlerException` 消费。

```java
private void processDispatchResult(HttpServletRequest request, HttpServletResponse response,
        @Nullable HandlerExecutionChain mappedHandler, @Nullable ModelAndView mv,
        @Nullable Exception exception) throws Exception {

    boolean errorView = false;

    if (exception != null) {
        if (exception instanceof ModelAndViewDefiningException) {
            mv = ((ModelAndViewDefiningException) exception).getModelAndView();
        } else {
            Object handler = (mappedHandler != null ? mappedHandler.getHandler() : null);
            // ★ 交给 HandlerExceptionResolver（@ExceptionHandler / ResponseStatusExceptionResolver / DefaultHandlerExceptionResolver）
            mv = processHandlerException(request, response, handler, exception);
            errorView = (mv != null);
        }
    }

    if (mv != null && !mv.wasCleared()) {
        render(mv, request, response);
    }

    if (mappedHandler != null) {
        // ★ 传的是 exception 变量（局部变量已被 resolver 消费，但这里还是原值）
        mappedHandler.triggerAfterCompletion(request, response, null);
    }
}
```

**注意**：`triggerAfterCompletion(request, response, null)` —— **硬编码 `null`**。所以 `afterCompletion` **永远拿不到原始异常**。

**这是 Spring 的设计**：**异常已被 `@ExceptionHandler` 处理，视为「正常完成」**。

**如果要在 `afterCompletion` 里感知异常**：

```java
// 方案一：在 preHandle 里塞一个标记
request.setAttribute("startTime", System.currentTimeMillis());

// 方案二：用 @ControllerAdvice 记录异常到 request attribute
@RestControllerAdvice
public class GlobalExceptionHandler {
    @ExceptionHandler(Exception.class)
    public Result<?> handle(Exception e, HttpServletRequest req) {
        req.setAttribute("handledException", e);
        return Result.fail(500, e.getMessage());
    }
}

// 方案三：用 AOP 的 @AfterThrowing（能拿到原始异常）
```

### 2.7 `Filter` 与 `Interceptor` 的异常边界

**关键事实**：**`DispatcherServlet` 自己 catch 了异常，不会抛给 `Filter`**。

```java
// DispatcherServlet.doDispatch 的兜底
catch (Exception ex) {
    triggerAfterCompletion(processedRequest, response, mappedHandler, ex);
} catch (Throwable err) {
    triggerAfterCompletion(processedRequest, response, mappedHandler,
            new NestedServletException("Handler processing failed", err));
}
```

**所以**：

```
Filter 里 try-catch 抓不到 Controller 的业务异常（已被 @ExceptionHandler 处理）
Filter 里 try-catch 能抓到：
  · Interceptor.preHandle 抛的异常（若未处理）
  · Filter 自身抛的异常
  · 响应写入失败（ClientAbortException）
```

**`@ControllerAdvice` 抓不到的情况**：

| 场景 | 原因 | 解决 |
|---|---|---|
| `Filter` 抛异常 | 还没进 `DispatcherServlet` | Filter 自己 try-catch |
| 404（`NoHandlerFoundException`） | 默认 `throwExceptionIfNoHandlerFound=false` | 开启配置 |
| 静态资源 404 | 由 `DefaultServlet` 处理 | 配 `ErrorController` |
| `Interceptor.preHandle` 抛异常 | **能抓到**（`HandlerExecutionChain` 内） | — |
| 异步请求异常 | 不在原线程 | 配 `AsyncUncaughtExceptionHandler` |
| 响应已提交（`getWriter()` 后） | 无法再改 | 提前判断 |
| `ErrorController` 内异常 | 已兜底 | — |

**404 处理**：

```yaml
spring:
  mvc:
    throw-exception-if-no-handler-found: true
  web:
    resources:
      add-mappings: false   # 关闭静态资源映射（否则 404 走静态资源）
```

```java
@ExceptionHandler(NoHandlerFoundException.class)
public ResponseEntity<Result<?>> handle404(NoHandlerFoundException e) {
    return ResponseEntity.status(404).body(Result.fail(404, "接口不存在: " + e.getRequestURL()));
}
```

### 2.8 `OncePerRequestFilter`

```java
public abstract class OncePerRequestFilter extends GenericFilterBean {

    public static final String ALREADY_FILTERED_SUFFIX = ".FILTERED";

    @Override
    public final void doFilter(ServletRequest request, ServletResponse response, FilterChain filterChain)
            throws ServletException, IOException {

        String alreadyFilteredAttributeName = getAlreadyFilteredAttributeName();
        boolean hasAlreadyFilteredAttribute = request.getAttribute(alreadyFilteredAttributeName) != null;

        if (skipDispatch(request) || shouldNotFilter(request)) {
            filterChain.doFilter(request, response);
        } else if (hasAlreadyFilteredAttribute) {
            // ★ 已执行过 → 直接放行（避免异步 dispatch / forward / include 时重复执行）
            filterChain.doFilter(request, response);
        } else {
            request.setAttribute(alreadyFilteredAttributeName, Boolean.TRUE);
            try {
                doFilterInternal(request, response, filterChain);
            } finally {
                request.removeAttribute(alreadyFilteredAttributeName);
            }
        }
    }

    protected abstract void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
            FilterChain filterChain) throws ServletException, IOException;
}
```

**为什么需要**：

```
一个请求可能经过多次 Filter：
① 正常请求
② forward（RequestDispatcher.forward）
③ include
④ 异步 dispatch（AsyncContext.dispatch）
⑤ ERROR dispatch（错误页）

普通 Filter 会执行多次 → 重复记录日志 / 重复鉴权
OncePerRequestFilter 用 request attribute 标记 → 只执行一次
```

**Spring Security 的 `OncePerRequestFilter`**：`SecurityContextPersistenceFilter` / `JwtAuthenticationFilter` 都继承它。

### 2.9 `Filter` 修改请求/响应体

**请求体可重复读**：

```java
public class CachedBodyFilter extends OncePerRequestFilter {

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
            FilterChain chain) throws ServletException, IOException {
        if (!isJsonRequest(request)) {
            chain.doFilter(request, response);
            return;
        }
        // ★ 包装
        ContentCachingRequestWrapper wrapped = new ContentCachingRequestWrapper(request);
        chain.doFilter(wrapped, response);
    }

    private boolean isJsonRequest(HttpServletRequest req) {
        String ct = req.getContentType();
        return ct != null && ct.contains("application/json");
    }
}
```

**坑**：`ContentCachingRequestWrapper.getContentAsByteArray()` **只有在 body 被读过之后才有内容**。

**原因**：它是「读的时候顺便缓存」，不是「一开始就读完」。

**修复**（强制读一次）：

```java
ContentCachingRequestWrapper wrapped = new ContentCachingRequestWrapper(request);
chain.doFilter(wrapped, response);
// 或者在下游读之前，主动触发一次读取
```

**更彻底的方案**：自定义 Wrapper，构造时读完：

```java
public class RepeatedlyReadableRequestWrapper extends HttpServletRequestWrapper {

    private final byte[] body;

    public RepeatedlyReadableRequestWrapper(HttpServletRequest request) throws IOException {
        super(request);
        this.body = StreamUtils.copyToByteArray(request.getInputStream());
    }

    @Override
    public ServletInputStream getInputStream() {
        ByteArrayInputStream bais = new ByteArrayInputStream(body);
        return new ServletInputStream() {
            @Override public boolean isFinished() { return bais.available() == 0; }
            @Override public boolean isReady() { return true; }
            @Override public void setReadListener(ReadListener listener) { }
            @Override public int read() { return bais.read(); }
        };
    }

    @Override
    public BufferedReader getReader() {
        return new BufferedReader(new InputStreamReader(getInputStream(), getCharacterEncoding()));
    }
}
```

**响应体缓存**：

```java
public class ResponseWrapper extends HttpServletResponseWrapper {

    private final ByteArrayOutputStream buffer = new ByteArrayOutputStream();
    private final ServletOutputStream outputStream;
    private final PrintWriter writer;

    public ResponseWrapper(HttpServletResponse response) throws IOException {
        super(response);
        this.outputStream = new ServletOutputStream() {
            @Override public void write(int b) { buffer.write(b); }
            @Override public boolean isReady() { return true; }
            @Override public void setWriteListener(WriteListener listener) { }
        };
        this.writer = new PrintWriter(new OutputStreamWriter(buffer, response.getCharacterEncoding()));
    }

    @Override public ServletOutputStream getOutputStream() { return outputStream; }
    @Override public PrintWriter getWriter() { return writer; }

    public byte[] getBody() {
        writer.flush();
        return buffer.toByteArray();
    }
}
```

**用途**：**统一响应加密、响应体审计、响应日志**。

### 2.10 `CorsFilter` 与 `CorsInterceptor`

**跨域必须用 `Filter` 或 `CorsConfigurationSource`**，不能用 `Interceptor`。

**原因**：**`preHandle` 返回 `false` 时，`CORS` 响应头已经需要写入了**，而 `Interceptor` 在 `DispatcherServlet` 里，**预检请求（`OPTIONS`）不会匹配到 `Handler`**（没有 `@RequestMapping` 处理 `OPTIONS`）。

```java
@Configuration
public class CorsConfig {

    @Bean
    public CorsFilter corsFilter() {
        CorsConfiguration config = new CorsConfiguration();
        config.addAllowedOriginPattern("*");            // ★ 用 Pattern，不能同时用 allowCredentials(true) + "*"
        config.addAllowedHeader("*");
        config.addAllowedMethod("*");
        config.setAllowCredentials(true);
        config.setMaxAge(3600L);

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", config);
        return new CorsFilter(source);
    }
}
```

**坑**：**`allowedOrigins("*")` + `allowCredentials(true)` → 报错**。

```
java.lang.IllegalArgumentException: When allowCredentials is true,
allowedOrigins cannot contain the special value "*" since that cannot be set
on the "Access-Control-Allow-Origin" response header.
To allow credentials to a set of origins, list them explicitly
or consider using "allowedOriginPatterns" instead.
```

**修复**：用 `addAllowedOriginPattern("*")`。

---

## 3. 正确用法

### 3.1 完整的 `Filter` 链（推荐顺序）

```java
@Configuration
public class FilterChainConfig {

    /** ① traceId（最外层，所有日志都能带上） */
    @Bean
    public FilterRegistrationBean<TraceIdFilter> traceIdFilter() {
        FilterRegistrationBean<TraceIdFilter> bean = new FilterRegistrationBean<>();
        bean.setFilter(new TraceIdFilter());
        bean.addUrlPatterns("/*");
        bean.setOrder(Ordered.HIGHEST_PRECEDENCE);
        return bean;
    }

    /** ② CORS（预检请求要最先响应） */
    @Bean
    public FilterRegistrationBean<CorsFilter> corsFilter() {
        FilterRegistrationBean<CorsFilter> bean = new FilterRegistrationBean<>(new CorsFilter(corsSource()));
        bean.addUrlPatterns("/*");
        bean.setOrder(Ordered.HIGHEST_PRECEDENCE + 1);
        return bean;
    }

    /** ③ 请求体缓存（供后续读 body） */
    @Bean
    public FilterRegistrationBean<CachedBodyFilter> cachedBodyFilter() {
        FilterRegistrationBean<CachedBodyFilter> bean = new FilterRegistrationBean<>();
        bean.setFilter(new CachedBodyFilter());
        bean.addUrlPatterns("/api/*");
        bean.setOrder(Ordered.HIGHEST_PRECEDENCE + 10);
        return bean;
    }

    /** ④ XSS 过滤 */
    @Bean
    public FilterRegistrationBean<XssFilter> xssFilter() {
        FilterRegistrationBean<XssFilter> bean = new FilterRegistrationBean<>();
        bean.setFilter(new XssFilter());
        bean.addUrlPatterns("/api/*");
        bean.setOrder(Ordered.HIGHEST_PRECEDENCE + 20);
        return bean;
    }
}
```

### 3.2 完整的 `Interceptor` 链

```java
@Configuration
@RequiredArgsConstructor
public class WebMvcConfig implements WebMvcConfigurer {

    private final AuthInterceptor authInterceptor;
    private final AccessLogInterceptor accessLogInterceptor;
    private final IdempotentInterceptor idempotentInterceptor;

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        // ① 访问日志（最外层）
        registry.addInterceptor(accessLogInterceptor)
                .addPathPatterns("/**")
                .excludePathPatterns("/actuator/**", "/error", "/favicon.ico")
                .order(1);

        // ② 登录 + 权限
        registry.addInterceptor(authInterceptor)
                .addPathPatterns("/api/**")
                .excludePathPatterns(
                        "/api/v1/auth/login",
                        "/api/v1/auth/register",
                        "/api/v1/public/**")
                .order(2);

        // ③ 幂等
        registry.addInterceptor(idempotentInterceptor)
                .addPathPatterns("/api/**")
                .order(3);
    }
}
```

### 3.3 `AuthInterceptor` 标准实现

```java
@Component
@RequiredArgsConstructor
public class AuthInterceptor implements HandlerInterceptor {

    private final JwtUtil jwtUtil;
    private final ObjectMapper objectMapper;

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler)
            throws Exception {

        // ★ ① 放行非 Controller 的 Handler（如 ResourceHttpRequestHandler）
        if (!(handler instanceof HandlerMethod handlerMethod)) {
            return true;
        }

        // ★ ② 放行带 @Public 注解的方法
        if (handlerMethod.hasMethodAnnotation(Public.class)
                || handlerMethod.getBeanType().isAnnotationPresent(Public.class)) {
            return true;
        }

        // ★ ③ 校验 token
        String token = extractToken(request);
        if (!StringUtils.hasText(token)) {
            writeError(response, 401, "未登录");
            return false;
        }

        try {
            Claims claims = jwtUtil.parse(token);
            UserContext ctx = new UserContext(
                    Long.valueOf(claims.getSubject()),
                    claims.get("username", String.class),
                    claims.get("roles", List.class));
            UserContextHolder.set(ctx);
        } catch (ExpiredJwtException e) {
            writeError(response, 401, "token 已过期");
            return false;
        } catch (JwtException e) {
            writeError(response, 401, "token 无效");
            return false;
        }

        // ★ ④ 权限校验
        RequirePermission rp = handlerMethod.getMethodAnnotation(RequirePermission.class);
        if (rp != null && !UserContextHolder.get().hasAnyPermission(rp.value())) {
            writeError(response, 403, "无权限");
            return false;
        }

        return true;
    }

    @Override
    public void afterCompletion(HttpServletRequest request, HttpServletResponse response,
            Object handler, Exception ex) {
        // ★ 必须清理 ThreadLocal（线程池复用）
        UserContextHolder.clear();
    }

    private String extractToken(HttpServletRequest request) {
        String header = request.getHeader("Authorization");
        if (StringUtils.hasText(header) && header.startsWith("Bearer ")) {
            return header.substring(7);
        }
        return request.getParameter("token");
    }

    private void writeError(HttpServletResponse response, int code, String msg) throws IOException {
        response.setStatus(code);
        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write(objectMapper.writeValueAsString(Result.fail(code, msg)));
    }
}
```

### 3.4 `AccessLogInterceptor`

```java
@Slf4j
@Component
public class AccessLogInterceptor implements HandlerInterceptor {

    private static final String START_TIME = "__start_time__";

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        request.setAttribute(START_TIME, System.currentTimeMillis());
        return true;
    }

    @Override
    public void afterCompletion(HttpServletRequest request, HttpServletResponse response,
            Object handler, Exception ex) {
        Long start = (Long) request.getAttribute(START_TIME);
        long cost = start == null ? -1 : System.currentTimeMillis() - start;

        String uri = request.getRequestURI();
        String handlerName = "-";
        if (handler instanceof HandlerMethod hm) {
            handlerName = hm.getBeanType().getSimpleName() + "#" + hm.getMethod().getName();
        }

        if (ex != null) {
            log.warn("{} {} -> {} cost={}ms handler={} ex={}", request.getMethod(), uri,
                    response.getStatus(), cost, handlerName, ex.toString());
        } else {
            log.info("{} {} -> {} cost={}ms handler={}", request.getMethod(), uri,
                    response.getStatus(), cost, handlerName);
        }
    }
}
```

### 3.5 `IdempotentInterceptor`（幂等）

```java
@Component
@RequiredArgsConstructor
public class IdempotentInterceptor implements HandlerInterceptor {

    private final StringRedisTemplate redis;

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler)
            throws Exception {
        if (!(handler instanceof HandlerMethod hm)) {
            return true;
        }
        Idempotent ann = hm.getMethodAnnotation(Idempotent.class);
        if (ann == null) {
            return true;
        }

        String idemKey = ann.key();
        String value = request.getHeader(idemKey);
        if (!StringUtils.hasText(value)) {
            value = request.getParameter(idemKey);
        }
        if (!StringUtils.hasText(value)) {
            throw new BizException(400, "缺少幂等键: " + idemKey);
        }

        // ★ SETNX + 过期
        String key = "idem:" + request.getRequestURI() + ":" + value;
        Boolean ok = redis.opsForValue().setIfAbsent(key, "1", ann.expire(), TimeUnit.SECONDS);
        if (!Boolean.TRUE.equals(ok)) {
            throw new BizException(409, "重复请求");
        }
        return true;
    }
}
```

### 3.6 `Filter` vs `Interceptor` 的选型决策树

```
需要包装 / 替换 HttpServletRequest 或 HttpServletResponse？
  ├── 是 → Filter
  └── 否 ↓

需要拦截「不是 Controller」的请求（静态资源、404、其他 Servlet）？
  ├── 是 → Filter
  └── 否 ↓

需要读取 @RequestMapping 的注解（如 @Public / @RequirePermission）？
  ├── 是 → Interceptor
  └── 否 ↓

需要拿到方法参数 / 修改返回值？
  ├── 是 → AOP
  └── 否 ↓

需要在 Service 层生效（不只 Controller）？
  ├── 是 → AOP
  └── 否 → Interceptor
```

### 3.7 `ThreadLocal` 的清理

```java
// ★ 三处都要清理
public class UserContextHolder {
    private static final ThreadLocal<UserContext> HOLDER = new ThreadLocal<>();

    public static void set(UserContext ctx) { HOLDER.set(ctx); }
    public static UserContext get() { return HOLDER.get(); }
    public static void clear() { HOLDER.remove(); }
}
```

| 场景 | 清理位置 |
|---|---|
| 同步请求 | `Interceptor.afterCompletion` |
| 异步请求 | `AsyncHandlerInterceptor.afterConcurrentHandlingStarted` + 异步回调的 `finally` |
| Filter 里的 `MDC` | `Filter.doFilter` 的 `finally` |
| 线程池任务 | 任务的 `finally` |

**坑**：**只清理 `afterCompletion` → 异步请求泄漏**。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Servlet 2.3 | `Filter` |
| Servlet 3.0 | 异步 `Filter`（`AsyncListener`）；`@WebFilter` |
| Servlet 3.1 | 非阻塞 IO（`ReadListener` / `WriteListener`） |
| Spring 3.2 | `AsyncHandlerInterceptor` |
| Spring 4.3 | `HandlerInterceptor` 提供默认实现（`default` 方法） |
| Spring 5.0 | `PathPatternParser`（Interceptor 路径匹配更快） |
| Spring 5.3 | `PathPatternParser` 默认 |
| Spring 6.0 | `jakarta.servlet.*`（`javax.*` → `jakarta.*`） |

---

## 5. 对比与选型

### 5.1 三种机制的完整对比

| 维度 | `Filter` | `Interceptor` | `AOP` |
|---|---|---|---|
| 生效范围 | 所有请求 | 所有 `Handler` | 指定 Bean 方法 |
| 能否拿 `HandlerMethod` | ❌ | ✅ | ✅（`MethodSignature`） |
| 能否拿方法参数 | ❌ | ❌ | ✅ |
| 能否改返回值 | ❌ | ❌ | ✅ |
| 能否包装 request/response | ✅ | ❌ | ❌ |
| 能否访问 `ModelAndView` | ❌ | ✅（`postHandle`） | ❌ |
| 是否受 `@Order` 控制 | ✅（`FilterRegistrationBean.setOrder`） | ✅（`registry.order`） | ✅（`@Order`） |
| 异常能否被 `@ControllerAdvice` 抓 | ❌ | ✅ | ✅ |
| 能否拿原始异常 | ✅ | ❌（`afterCompletion` 的 `ex` 恒为 `null`） | ✅（`@AfterThrowing`） |
| 是否依赖 Spring | ❌ | ✅ | ✅ |
| 典型用途 | 编码、CORS、traceId、body 缓存、XSS | 登录、权限、日志、幂等 | 事务、缓存、限流、监控 |

### 5.2 `Filter` vs `Interceptor` 的经典选择

| 需求 | 选 | 理由 |
|---|---|---|
| 修改请求体 | `Filter` | 需要 `HttpServletRequestWrapper` |
| 修改响应体 | `Filter` | 需要 `HttpServletResponseWrapper` |
| 跨域 | `Filter` | 预检请求不匹配 `Handler` |
| 编码 | `Filter` | 要在读 body 之前设置 |
| traceId | `Filter` | 要覆盖所有请求（含静态资源） |
| 登录校验 | `Interceptor` | 需要 `HandlerMethod` 判断 `@Public` |
| 权限校验 | `Interceptor` | 需要方法上的注解 |
| 访问日志 | `Interceptor` | 需要 Handler 名 |
| 防重复提交 | `Interceptor` | 需要方法上的 `@Idempotent` |
| 事务 | `AOP` | 要在 Service 层 |
| 缓存 | `AOP` | 要在 Service 层 |
| 限流 | `AOP` 或 `Interceptor` | 看是否需要方法参数 |

### 5.3 `HandlerInterceptor` vs `HandlerInterceptorAdapter`

| | `HandlerInterceptor` | `HandlerInterceptorAdapter` |
|---|---|---|
| Spring 4.3 前 | 必须实现 3 个方法 | 适配器，可只覆写需要的 |
| Spring 4.3+ | **`default` 方法，直接实现** | **已废弃** |

**Spring 6 已删除 `HandlerInterceptorAdapter`**。

---

## 6. 常见坑

### 6.1 坑一：`preHandle` 返回 `false` 但没写响应

```java
@Override
public boolean preHandle(...) {
    if (!auth) {
        return false;   // ❌ 前端收到 200 + 空 body
    }
    return true;
}
```

**修复**：**必须自己写状态码 + body**。

### 6.2 坑二：`@ControllerAdvice` 抓不到 `Interceptor.preHandle` 的异常？

**事实**：**能抓到**（`preHandle` 在 `doDispatch` 的 `try` 块内）。

**但**：如果 `preHandle` 里 `response.getWriter().write()` 后再抛异常 → **响应已提交，无法改**。

**所以**：**`preHandle` 里要么写响应返回 `false`，要么抛异常，不要两者都做**。

### 6.3 坑三：`@ControllerAdvice` 抓不到 `Filter` 的异常

**原因**：`Filter` 在 `DispatcherServlet` 之外。

**修复**：`Filter` 自己 try-catch。

```java
@Override
public void doFilter(ServletRequest req, ServletResponse resp, FilterChain chain) throws IOException {
    try {
        chain.doFilter(req, resp);
    } catch (BizException e) {
        writeJson(resp, e.getCode(), e.getMessage());
    } catch (Exception e) {
        writeJson(resp, 500, "系统异常");
    }
}
```

### 6.4 坑四：`afterCompletion` 拿不到异常

见 2.6。**`triggerAfterCompletion(request, response, null)` 硬编码 `null`**。

**修复**：用 `request.setAttribute` 传递，或改用 AOP。

### 6.5 坑五：`ThreadLocal` 泄漏

```java
@Override
public boolean preHandle(...) {
    UserContextHolder.set(ctx);
    return true;
}
// ❌ 没有 afterCompletion 清理
```

**后果**：**线程池复用 → 下一个请求拿到上一个用户**（越权）。

**修复**：`afterCompletion` 里 `clear()`。

### 6.6 坑六：`MDC` 泄漏

```java
MDC.put("traceId", traceId);
chain.doFilter(request, response);
// ❌ 没清理
```

**修复**：`finally { MDC.clear(); }`。

### 6.7 坑七：`Filter` 顺序错乱导致 body 读不到

```
错误顺序：
  AuthFilter（读 body）→ CachedBodyFilter（包装）

正确顺序：
  CachedBodyFilter（包装）→ AuthFilter（读 body）
```

**排查**：`--debug` 或断点看 `FilterChain` 的 filter 数组。

### 6.8 坑八：`Interceptor` 的 `excludePathPatterns` 不生效

```java
registry.addInterceptor(authInterceptor)
        .addPathPatterns("/api/**")
        .excludePathPatterns("/api/auth/login");   // ❌ 尾斜杠问题
```

**原因**：`/api/auth/login/` 与 `/api/auth/login` 不匹配。

**修复**：

```java
.excludePathPatterns("/api/auth/login", "/api/auth/login/");
```

**`PathPatternParser` 下的匹配规则**：

| 模式 | 匹配 |
|---|---|
| `/api/**` | `/api/a`、`/api/a/b` |
| `/api/*` | `/api/a`（不匹配 `/api/a/b`） |
| `/api/{id}` | `/api/123` |
| `/api/{id:\\d+}` | `/api/123`（不匹配 `/api/abc`） |

### 6.9 坑九：`Interceptor` 对静态资源也生效

```java
registry.addInterceptor(authInterceptor).addPathPatterns("/**");
// ❌ 静态资源也被拦截 → 登录页的 css/js 401
```

**修复**：`excludePathPatterns("/static/**", "/favicon.ico", "/error")`。

### 6.10 坑十：`AsyncHandlerInterceptor` 未实现导致异步泄漏

```java
// ❌ 只有 HandlerInterceptor
@Override
public void afterCompletion(...) { UserContextHolder.clear(); }
```

**异步请求**：`afterCompletion` 在**异步线程**执行，但 `preHandle` 的 `ThreadLocal` 在**主线程**，**两个线程不同** → 主线程的 `ThreadLocal` 永远不清理。

**修复**：实现 `AsyncHandlerInterceptor.afterConcurrentHandlingStarted`。

### 6.11 坑十一：`Filter` 里 `response.getWriter()` 与 `getOutputStream()` 混用

```java
resp.getWriter().write("x");
resp.getOutputStream().write(bytes);   // ❌ IllegalStateException
```

**规则**：**一个响应只能用其中一个**。

### 6.12 坑十二：`Filter` 里读 body 后下游读不到

```java
// ❌ 直接读
String body = StreamUtils.copyToString(req.getInputStream(), UTF_8);
chain.doFilter(req, resp);   // 下游 @RequestBody 拿到空
```

**修复**：包装成 `RepeatedlyReadableRequestWrapper`。

### 6.13 坑十三：`OncePerRequestFilter` 在异步请求中不执行

```java
public class MyFilter extends OncePerRequestFilter {
    @Override
    protected boolean shouldNotFilterAsyncDispatch() {
        return false;   // ★ 默认 true（异步 dispatch 不执行）
    }
}
```

**默认行为**：**异步 dispatch 时不执行**（`shouldNotFilterAsyncDispatch` 返回 `true`）。

### 6.14 坑十四：`CorsFilter` 与 `WebMvcConfigurer.addCorsMappings` 重复

```java
// ❌ 两处都配 → 响应头重复 → 浏览器报错
```

**规则**：**只配一处**。推荐 `CorsFilter`（覆盖所有请求，包括 404）。

### 6.15 坑十五：`Interceptor` 里拿不到 `@RequestBody` 的参数

```java
@Override
public boolean preHandle(HttpServletRequest req, ...) {
    // ❌ 此时 body 还没被解析
}
```

**原因**：**`preHandle` 在参数解析之前执行**。

**修复**：用 AOP（`@Around` 能拿 `getArgs()`），或从 `request.getAttribute` 里取（需 `Filter` 提前解析）。

---

## 7. 自测

### 概念问

1. `Filter` / `Interceptor` / `AOP` 分别由谁调用？作用范围？
2. `Interceptor` 的三个方法的执行顺序？`preHandle` 返回 `false` 时会发生什么？
3. 为什么 `afterCompletion` 的 `ex` 参数永远是 `null`？

### 对比问

4. 跨域为什么必须用 `Filter` 而不能用 `Interceptor`？
5. `OncePerRequestFilter` 解决什么问题？
6. `ContentCachingRequestWrapper` 为什么有时拿不到 body？

### 场景问

7. 「`@ControllerAdvice` 抓不到某个异常」——列举 5 种可能。
8. 「`ThreadLocal` 里存了用户，下一个请求拿到上一个用户」——原因与修复？
9. 「`preHandle` 返回 `false`，前端收到 200 空响应」——原因？

### 参考答案要点

1. `Filter`：Tomcat 的 `ApplicationFilterChain` 调用，作用于所有请求（含静态资源）；`Interceptor`：`DispatcherServlet.doDispatch` 调用，只作用于匹配到 `Handler` 的请求；`AOP`：代理对象调用，作用于指定 Bean 的方法。
2. `preHandle`（正序）→ `Handler` → `postHandle`（逆序）→ 视图渲染 → `afterCompletion`（逆序）。`preHandle` 返回 `false` → 后续 `preHandle` 和 `Handler` 不执行，**已执行过的 `preHandle` 对应的 `afterCompletion` 会被调用**（`triggerAfterCompletion`），响应由 `preHandle` 自己写。
3. `processDispatchResult` 里调用 `mappedHandler.triggerAfterCompletion(request, response, null)`，硬编码 `null`。因为异常已被 `HandlerExceptionResolver`（`@ExceptionHandler`）处理，Spring 视为「正常完成」。
4. 预检请求（`OPTIONS`）不匹配任何 `@RequestMapping`，`DispatcherServlet` 会走 `DefaultServletHttpRequestHandler` 或直接 404，`Interceptor` 不会执行；且 CORS 响应头必须在响应体写入前设置。`CorsFilter` 在 `Filter` 层，能覆盖所有请求。
5. 一个请求可能经过多次 `Filter`（forward / include / async dispatch / error dispatch），普通 `Filter` 会重复执行（重复鉴权、重复记日志）。`OncePerRequestFilter` 用 request attribute 标记，保证只执行一次。
6. `ContentCachingRequestWrapper` 是「读的时候顺便缓存」，如果下游没读 body（比如 `@RequestParam` 接口），缓存就是空的。修复：自定义 Wrapper 在构造时读完 `InputStream`。
7. ① `Filter` 抛的异常（在 `DispatcherServlet` 之外）；② 404（`throwExceptionIfNoHandlerFound` 未开启）；③ 静态资源 404（`DefaultServlet` 处理）；④ 异步请求异常（不在原线程）；⑤ 响应已提交（`getWriter()` 后）；⑥ `ErrorController` 内异常；⑦ `Interceptor.preHandle` 写了响应又抛异常。
8. `ThreadLocal` 没清理，Tomcat 线程池复用线程 → 下一个请求的 `get()` 拿到上一个请求的值。修复：`Interceptor.afterCompletion` 里 `remove()`；异步请求还要实现 `AsyncHandlerInterceptor.afterConcurrentHandlingStarted`；`MDC` 在 `Filter` 的 `finally` 里 `clear()`。
9. `DispatcherServlet` 认为 `preHandle` 已处理完请求（`applyPreHandle` 返回 `false` 后直接 `return`），不会写任何响应。修复：`preHandle` 里手动 `response.setStatus()` + 写 body。

---

## 8. 延伸阅读

- 上一章：事务边界与全局异常处理
- 下一章：Spring Boot 自动配置与启动流程
- 本卷第 1 章：Servlet 规范（`Filter` / `Listener`）
- 本卷第 6 章：`doDispatch` 全链路
- 本卷第 8 章：`@ControllerAdvice` 与异常体系
- Servlet 规范 3.1「Filtering」
- Spring 官方文档「Interceptors」「CORS」

---

**下一章** → [第 10 章 · Spring Boot 自动配置与启动流程](10-Spring-Boot自动配置与启动流程.md)