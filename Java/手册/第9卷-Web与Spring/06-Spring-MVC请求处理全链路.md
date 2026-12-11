# 第 6 章 · Spring MVC 请求处理全链路

> **一句话结论**：**所有请求都进 `DispatcherServlet.doDispatch`**，它按 9 大组件依次干活：`HandlerMapping`（找 handler）→ `HandlerAdapter`（调 handler）→ `HandlerInterceptor`（前置/后置）→ `HandlerMethodArgumentResolver`（参数绑定）→ 业务方法 → `HandlerMethodReturnValueHandler`（返回值处理）→ `ViewResolver`（视图解析）。
> **`DispatcherServlet` 本质是一个 `Servlet`**，继承链 `HttpServlet → HttpServletBean → FrameworkServlet → DispatcherServlet`。
> **出问题先看「请求有没有到 `DispatcherServlet`」**——没到就是 Filter/Tomcat 层的问题，到了再看 `HandlerMapping` 有没有匹配上。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. Servlet 生命周期与 `service()` | 本卷第 1 章 |
| 2. Tomcat 的 `Connector` / `Container` | 本卷第 2 章 |
| 3. IoC 容器与 Bean 生命周期 | 本卷第 3 章 |

---

## 1. 它解决什么问题

### 1.1 Servlet 时代的手写分发

```java
public class OrderServlet extends HttpServlet {
    @Override
    protected void doGet(HttpServletRequest req, HttpServletResponse resp) throws IOException {
        String path = req.getRequestURI();
        if ("/order/list".equals(path)) {
            String page = req.getParameter("page");
            List<Order> list = orderService.list(Integer.parseInt(page));
            resp.setContentType("application/json");
            resp.getWriter().write(JsonUtil.toJson(list));
        } else if ("/order/detail".equals(path)) {
            // ...
        } else {
            resp.sendError(404);
        }
    }
}
```

**问题**：

| 问题 | 说明 |
|---|---|
| **硬编码分发** | `if-else` 越来越长 |
| **参数解析重复** | 每个方法都要 `getParameter` + 类型转换 |
| **返回值序列化重复** | 每个方法都要 `setContentType` + `write` |
| **异常处理分散** | 每个方法都要 `try-catch` |
| **无法复用** | 拦截/日志/鉴权无法统一 |

**Spring MVC 的价值**：**用「注解 + 反射」把分发、参数绑定、序列化、异常处理全部自动化**。

### 1.2 九大组件

| 组件 | 作用 |
|---|---|
| **`HandlerMapping`** | 根据 URL 找 `Handler`（含拦截器链） |
| **`HandlerAdapter`** | 调用 `Handler`（适配不同类型的 handler） |
| **`HandlerExceptionResolver`** | 异常处理 |
| **`ViewResolver`** | 视图解析（JSP/Thymeleaf/FreeMarker） |
| **`RequestToViewNameTranslator`** | 无返回视图名时，从请求推导 |
| **`LocaleResolver`** | 国际化 |
| **`ThemeResolver`** | 主题 |
| **`MultipartResolver`** | 文件上传 |
| **`FlashMapManager`** | 重定向传参 |

**初始化**（`DispatcherServlet.initStrategies`）：

```java
protected void initStrategies(ApplicationContext context) {
    initMultipartResolver(context);
    initLocaleResolver(context);
    initThemeResolver(context);
    initHandlerMappings(context);        // ★
    initHandlerAdapters(context);        // ★
    initHandlerExceptionResolvers(context);
    initRequestToViewNameTranslator(context);
    initViewResolvers(context);
    initFlashMapManager(context);
}
```

**默认策略**：`DispatcherServlet.properties`

```properties
org.springframework.web.servlet.HandlerMapping=org.springframework.web.servlet.handler.BeanNameUrlHandlerMapping,\
	org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping

org.springframework.web.servlet.HandlerAdapter=org.springframework.web.servlet.mvc.HttpRequestHandlerAdapter,\
	org.springframework.web.servlet.mvc.SimpleControllerHandlerAdapter,\
	org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerAdapter
```

**注意**：**如果容器里有同类型的 Bean，就用容器的**（`detectAllHandlerMappings`）。

### 1.3 一次请求的完整链路

```
Tomcat NIOEndPoint
  └─ CoyoteAdapter.service
      └─ StandardEngineValve → StandardHostValve → StandardContextValve → StandardWrapperValve
          └─ ApplicationFilterChain.doFilter  （Filter 链）
              └─ DispatcherServlet.service（HttpServlet.service → FrameworkServlet.service）
                  └─ FrameworkServlet.processRequest
                      └─ DispatcherServlet.doService
                          └─ DispatcherServlet.doDispatch   ★ 核心
                              ├─ ① getHandler(request)            → HandlerExecutionChain
                              ├─ ② getHandlerAdapter(handler)     → HandlerAdapter
                              ├─ ③ mappedHandler.applyPreHandle() → 拦截器 preHandle
                              ├─ ④ ha.handle(...)                 → 执行业务方法
                              │     ├─ HandlerMethodArgumentResolver（参数解析）
                              │     ├─ 反射调用 controller 方法
                              │     └─ HandlerMethodReturnValueHandler（返回值处理）
                              ├─ ⑤ mappedHandler.applyPostHandle()→ 拦截器 postHandle
                              ├─ ⑥ processDispatchResult()
                              │     ├─ HandlerExceptionResolver（异常）
                              │     └─ render()（视图渲染）
                              └─ ⑦ mappedHandler.triggerAfterCompletion() → afterCompletion
```

---

## 2. 核心原理

### 2.1 `DispatcherServlet` 的继承链

```
javax.servlet.GenericServlet
  └─ javax.servlet.http.HttpServlet
      └─ HttpServletBean           （把 init-param 设成 Bean 属性）
          └─ FrameworkServlet      （创建/刷新 WebApplicationContext）
              └─ DispatcherServlet （MVC 核心）
```

**关键方法**：

```java
// HttpServletBean.init()
public final void init() throws ServletException {
    // 把 <init-param> 绑定到 Bean 属性
    PropertyValues pvs = new ServletConfigPropertyValues(getServletConfig(), this.requiredProperties);
    BeanWrapper bw = PropertyAccessorFactory.forBeanPropertyAccess(this);
    bw.setPropertyValues(pvs, true);
    initBeanWrapper(bw);
    initServletBean();   // ★ 子类实现
}

// FrameworkServlet.initServletBean()
protected final void initServletBean() throws ServletException {
    this.webApplicationContext = initWebApplicationContext();   // ★ 创建 IoC 容器
    initFrameworkServlet();
}

// FrameworkServlet.service()
protected void service(HttpServletRequest request, HttpServletResponse response) {
    HttpMethod httpMethod = HttpMethod.resolve(request.getMethod());
    if (httpMethod == HttpMethod.PATCH || httpMethod == null) {
        processRequest(request, response);   // ★ PATCH 直接处理
    } else {
        super.service(request, response);    // ★ 走 HttpServlet.doGet/doPost...
    }
}

// FrameworkServlet.doGet / doPost / doPut / doDelete → 都调 processRequest
protected final void processRequest(HttpServletRequest request, HttpServletResponse response) {
    long startTime = System.currentTimeMillis();
    Throwable failureCause = null;

    // ① 恢复 LocaleContext / RequestAttributes
    LocaleContext previousLocaleContext = LocaleContextHolder.getLocaleContext();
    LocaleContext localeContext = buildLocaleContext(request);
    RequestAttributes previousAttributes = RequestContextHolder.getRequestAttributes();
    ServletRequestAttributes requestAttributes = buildRequestAttributes(request, response, previousAttributes);
    if (requestAttributes != null) {
        RequestContextHolder.setRequestAttributes(requestAttributes);
    }

    initContextHolders(request, localeContext, requestAttributes);

    try {
        doService(request, response);   // ★ 子类实现 → DispatcherServlet.doService
    } catch (Throwable ex) {
        failureCause = ex;
        throw ex;
    } finally {
        // ② 清理 ThreadLocal（★ 防内存泄漏）
        resetContextHolders(request, previousLocaleContext, previousAttributes);
        if (requestAttributes != null) {
            requestAttributes.requestCompleted();
        }
        // ③ 发布 ServletRequestHandledEvent
        publishRequestHandledEvent(request, response, startTime, failureCause);
    }
}
```

**关键**：

- **`FrameworkServlet` 统一了 GET/POST/PUT/DELETE/PATCH 到 `processRequest`**
- **`RequestContextHolder` 用 `ThreadLocal` 存请求上下文**（`@RequestScope` 靠它）
- **`finally` 里清理 `ThreadLocal`**（**不清理会内存泄漏**）

### 2.2 `doDispatch` 逐行拆解

```java
protected void doDispatch(HttpServletRequest request, HttpServletResponse response) throws Exception {
    HttpServletRequest processedRequest = request;
    HandlerExecutionChain mappedHandler = null;
    boolean multipartRequestParsed = false;

    WebAsyncManager asyncManager = WebAsyncUtils.getAsyncManager(request);

    try {
        ModelAndView mv = null;
        Exception dispatchException = null;

        try {
            // ① 文件上传解析（如果是 multipart，包装 request）
            processedRequest = checkMultipart(request);
            multipartRequestParsed = (processedRequest != request);

            // ② ★ 找 Handler（RequestMappingHandlerMapping）
            mappedHandler = getHandler(processedRequest);
            if (mappedHandler == null) {
                noHandlerFound(processedRequest, response);   // 404
                return;
            }

            // ③ ★ 找 HandlerAdapter
            HandlerAdapter ha = getHandlerAdapter(mappedHandler.getHandler());

            // ④ 处理 Last-Modified（HTTP 缓存）
            String method = request.getMethod();
            boolean isGet = HttpMethod.GET.matches(method);
            if (isGet || HttpMethod.HEAD.matches(method)) {
                long lastModified = ha.getLastModified(request, mappedHandler.getHandler());
                if (new ServletWebRequest(request, response).checkNotModified(lastModified) && isGet) {
                    return;   // 304
                }
            }

            // ⑤ ★ 拦截器 preHandle
            if (!mappedHandler.applyPreHandle(processedRequest, response)) {
                return;   // 拦截器返回 false，中断
            }

            // ⑥ ★ 真正执行 handler（反射调用 controller 方法）
            mv = ha.handle(processedRequest, response, mappedHandler.getHandler());

            if (asyncManager.isConcurrentHandlingStarted()) {
                return;   // 异步请求，后续由 DeferredResult/Callable 完成
            }

            applyDefaultViewName(processedRequest, mv);

            // ⑦ ★ 拦截器 postHandle
            mappedHandler.applyPostHandle(processedRequest, response, mv);
        } catch (Exception ex) {
            dispatchException = ex;
        } catch (Throwable err) {
            dispatchException = new NestedServletException("Handler dispatch failed", err);
        }

        // ⑧ ★ 处理结果（异常处理 + 视图渲染）
        processDispatchResult(processedRequest, response, mappedHandler, mv, dispatchException);
    } catch (Exception ex) {
        triggerAfterCompletion(processedRequest, response, mappedHandler, ex);
    } finally {
        if (asyncManager.isConcurrentHandlingStarted()) {
            // 异步：不清理，留给异步线程
        } else if (mappedHandler != null) {
            // ⑨ ★ 拦截器 afterCompletion（无论成功失败）
            mappedHandler.triggerAfterCompletion(request, response, null);
        }
    }
}
```

**逐行要点**：

| 步骤 | 关键 |
|---|---|
| ① `checkMultipart` | `multipart/form-data` → `StandardMultipartHttpServletRequest` |
| ② `getHandler` | 遍历 `HandlerMapping`，第一个返回非 null 的赢 |
| ③ `getHandlerAdapter` | 遍历 `HandlerAdapter`，`supports(handler)` 为 true 的赢 |
| ④ `Last-Modified` | 返回 `304 Not Modified` |
| ⑤ `applyPreHandle` | **逆序？不，顺序执行**；有一个返回 `false` → **逆序执行已成功拦截器的 `afterCompletion`** |
| ⑥ `ha.handle` | `RequestMappingHandlerAdapter.handleInternal` |
| ⑦ `applyPostHandle` | **逆序执行** |
| ⑧ `processDispatchResult` | 异常 → `HandlerExceptionResolver`；否则 `render` |
| ⑨ `triggerAfterCompletion` | **逆序执行** |

### 2.3 `HandlerMapping` 的匹配

```java
// AbstractHandlerMapping.getHandler
public final HandlerExecutionChain getHandler(HttpServletRequest request) throws Exception {
    // ① 找 handler（子类实现）
    Object handler = getHandlerInternal(request);
    if (handler == null) {
        handler = getDefaultHandler();
    }
    if (handler == null) {
        return null;
    }
    // String → beanName → Bean
    if (handler instanceof String) {
        String handlerName = (String) handler;
        handler = obtainApplicationContext().getBean(handlerName);
    }

    // ② 包装成 HandlerExecutionChain（含拦截器）
    HandlerExecutionChain executionChain = getHandlerExecutionChain(handler, request);

    // ③ CORS 处理
    if (hasCorsConfigurationSource(handler) || CorsUtils.isPreFlightRequest(request)) {
        // ...
    }
    return executionChain;
}
```

**`RequestMappingHandlerMapping.getHandlerInternal`**：

```java
protected HandlerMethod getHandlerInternal(HttpServletRequest request) throws Exception {
    // ① 拿 lookup path（去掉 contextPath，解码）
    String lookupPath = initLookupPath(request);
    this.mappingRegistry.acquireReadLock();   // ★ 读写锁
    try {
        // ② 从 registry 里找最佳匹配
        HandlerMethod handlerMethod = lookupHandlerMethod(lookupPath, request);
        return (handlerMethod != null ? handlerMethod.createWithResolvedBean() : null);
    } finally {
        this.mappingRegistry.releaseReadLock();
    }
}
```

**`lookupHandlerMethod`**：

```java
protected HandlerMethod lookupHandlerMethod(String lookupPath, HttpServletRequest request) throws Exception {
    List<Match> matches = new ArrayList<>();

    // ① 精确匹配（/order/detail）
    List<T> directPathMatches = this.mappingRegistry.getMappingsByDirectPath(lookupPath);
    if (directPathMatches != null) {
        addMatchingMappings(directPathMatches, matches, request);
    }

    // ② 精确没匹配上 → 遍历所有（含通配符 /order/{id}）
    if (matches.isEmpty()) {
        addMatchingMappings(this.mappingRegistry.getRegistrations().keySet(), matches, request);
    }

    if (!matches.isEmpty()) {
        // ③ 排序，取最匹配的（★ 见 2.4）
        Match bestMatch = matches.get(0);
        if (matches.size() > 1) {
            Comparator<Match> comparator = new MatchComparator(getMappingComparator(request));
            matches.sort(comparator);
            bestMatch = matches.get(0);
            // 检查是否有歧义（相同排序）
            if (CorsUtils.isPreFlightRequest(request)) {
                return PREFLIGHT_AMBIGUOUS_MATCH;
            }
            Match secondBestMatch = matches.get(1);
            if (comparator.compare(bestMatch, secondBestMatch) == 0) {
                throw new IllegalStateException("Ambiguous handler methods mapped for '" + lookupPath + "': {" +
                        bestMatch.getHandlerMethod() + ", " + secondBestMatch.getHandlerMethod() + "}");
            }
        }
        return bestMatch.getHandlerMethod();
    }
    return null;
}
```

### 2.4 URL 匹配的优先级

**`AntPathMatcher` 的 pattern 比较**（`AntPatternComparator`）：

```
① 精确匹配（无通配符）                /order/detail
② 最长前缀的 URI 变量                /order/{id}/items
③ 通配符最少的                       /order/*
④ 通配符位置靠后的                   /order/**
⑤ 通配符总长度短的                   /*/detail
```

**示例**：

```java
@GetMapping("/order/detail")        // ① 最优先
@GetMapping("/order/{id}")          // ②
@GetMapping("/order/*")             // ③
@GetMapping("/order/**")            // ④
@GetMapping("/**")                  // ⑤ 兜底
```

**请求 `/order/detail`** → 命中 ①。

**`PathPatternParser`（Spring 5.3+ 默认）** 性能更好（预编译），但行为基本一致。

**坑**：**`/order/**` 会匹配 `/order` 本身吗**？

- `AntPathMatcher`：**不会**（`/order/**` 要求至少一个字符）
- `PathPatternParser`：**会**（`/order/**` 匹配 `/order`）

**Spring Boot 3.x 用 `PathPatternParser`**，行为有变化。

### 2.5 `HandlerAdapter` 与参数解析

```java
// RequestMappingHandlerAdapter.handleInternal
protected ModelAndView handleInternal(HttpServletRequest request,
        HttpServletResponse response, HandlerMethod handlerMethod) throws Exception {

    ModelAndView mav;
    checkRequest(request);   // 校验 HTTP 方法

    if (this.synchronizeOnSession) {
        HttpSession session = request.getSession(false);
        if (session != null) {
            Object mutex = WebUtils.getSessionMutex(session);
            synchronized (mutex) {
                mav = invokeHandlerMethod(request, response, handlerMethod);
            }
        } else {
            mav = invokeHandlerMethod(request, response, handlerMethod);
        }
    } else {
        mav = invokeHandlerMethod(request, response, handlerMethod);   // ★
    }
    return mav;
}

protected ModelAndView invokeHandlerMethod(HttpServletRequest request,
        HttpServletResponse response, HandlerMethod handlerMethod) throws Exception {

    ServletWebRequest webRequest = new ServletWebRequest(request, response);
    try {
        // ① @InitBinder（数据绑定器初始化）
        WebDataBinderFactory binderFactory = getDataBinderFactory(handlerMethod);

        // ② @ModelAttribute（模型属性）
        ModelFactory modelFactory = getModelFactory(handlerMethod, binderFactory);

        // ③ 包装成 ServletInvocableHandlerMethod
        ServletInvocableHandlerMethod invocableMethod =
                createInvocableHandlerMethod(handlerMethod);
        if (this.argumentResolvers != null) {
            invocableMethod.setHandlerMethodArgumentResolvers(this.argumentResolvers);
        }
        if (this.returnValueHandlers != null) {
            invocableMethod.setHandlerMethodReturnValueHandlers(this.returnValueHandlers);
        }
        invocableMethod.setDataBinderFactory(binderFactory);
        invocableMethod.setParameterNameDiscoverer(this.parameterNameDiscoverer);

        // ④ ModelAndViewContainer
        ModelAndViewContainer mavContainer = new ModelAndViewContainer();
        mavContainer.addAllAttributes(RequestContextUtils.getInputFlashMap(request));
        modelFactory.initModel(webRequest, mavContainer, invocableMethod);
        mavContainer.setIgnoreDefaultModelOnRedirect(this.ignoreDefaultModelOnRedirect);

        // ⑤ ★ 执行（参数解析 + 反射调用 + 返回值处理）
        invocableMethod.invokeAndHandle(webRequest, mavContainer);

        if (asyncManager.isConcurrentHandlingStarted()) {
            return null;
        }

        return getModelAndView(mavContainer, modelFactory, webRequest);
    } finally {
        webRequest.requestCompleted();
    }
}
```

**`InvocableHandlerMethod.invokeForRequest`**：

```java
public Object invokeForRequest(NativeWebRequest request, @Nullable ModelAndViewContainer mavContainer,
        Object... providedArgs) throws Exception {

    // ① ★ 解析参数（26 个 ArgumentResolver）
    Object[] args = getMethodArgumentValues(request, mavContainer, providedArgs);
    if (logger.isTraceEnabled()) {
        logger.trace("Arguments: " + Arrays.toString(args));
    }

    // ② ★ 反射调用
    return doInvoke(args);
}
```

**参数解析器链**（`HandlerMethodArgumentResolverComposite`）：

| 解析器 | 支持 |
|---|---|
| `RequestParamMethodArgumentResolver` | `@RequestParam` / 简单类型 |
| `RequestParamMapMethodArgumentResolver` | `@RequestParam Map` |
| `PathVariableMethodArgumentResolver` | `@PathVariable` |
| `PathVariableMapMethodArgumentResolver` | `@PathVariable Map` |
| `MatrixVariableMethodArgumentResolver` | `@MatrixVariable` |
| `RequestHeaderMethodArgumentResolver` | `@RequestHeader` |
| `RequestHeaderMapMethodArgumentResolver` | `@RequestHeader Map` |
| `ServletCookieValueMethodArgumentResolver` | `@CookieValue` |
| `ExpressionValueMethodArgumentResolver` | `@Value` |
| `SessionAttributeMethodArgumentResolver` | `@SessionAttribute` |
| `RequestAttributeMethodArgumentResolver` | `@RequestAttribute` |
| `ServletRequestMethodArgumentResolver` | `WebRequest` / `ServletRequest` / `InputStream` / `Locale` / `TimeZone` / `ZoneId` |
| `ServletResponseMethodArgumentResolver` | `ServletResponse` / `OutputStream` / `Writer` |
| `HttpEntityMethodProcessor` | `HttpEntity` / `RequestEntity` |
| `RedirectAttributesMethodArgumentResolver` | `RedirectAttributes` |
| `ModelMethodProcessor` | `Model` |
| `MapMethodProcessor` | `Map`（model） |
| `ErrorsMethodArgumentResolver` | `Errors` / `BindingResult` |
| `RequestResponseBodyMethodProcessor` | **`@RequestBody`** |
| `RequestPartMethodArgumentResolver` | `@RequestPart` |
| `SessionStatusMethodArgumentResolver` | `SessionStatus` |
| `PrincipalMethodArgumentResolver` | `Principal` |
| **`RequestParamMethodArgumentResolver`** | 无注解的简单类型 |
| **`ServletModelAttributeMethodProcessor`** | **无注解的 POJO**（表单绑定） |

**关键点**：

- **`@RequestBody` 走 `RequestResponseBodyMethodProcessor` → `HttpMessageConverter`**
- **无注解 POJO 走 `ServletModelAttributeMethodProcessor` → 表单绑定（`WebDataBinder`）**
- **无注解简单类型（`String`/`int`）走 `RequestParamMethodArgumentResolver`**

**`@RequestBody` vs 无注解 POJO**：

```java
// @RequestBody：读 body，用 Jackson 反序列化
@PostMapping("/order")
public Result create(@RequestBody CreateOrderCmd cmd) { }

// 无注解：从 query/form 参数绑定
@PostMapping("/order")
public Result create(CreateOrderCmd cmd) { }
```

**坑**：**`@RequestBody` 只能读一次流**。如果要在拦截器/Filter 里读 body，需要包装 `HttpServletRequest`（`ContentCachingRequestWrapper`）。

### 2.6 返回值处理

```java
// ServletInvocableHandlerMethod.invokeAndHandle
public void invokeAndHandle(ServletWebRequest webRequest, ModelAndViewContainer mavContainer,
        Object... providedArgs) throws Exception {

    // ① 反射调用，拿到返回值
    Object returnValue = invokeForRequest(webRequest, mavContainer, providedArgs);
    setResponseStatus(webRequest);

    // ② 返回 null 且请求已处理完（如写了 response）→ 结束
    if (returnValue == null) {
        if (isRequestNotModified(webRequest) || getResponseStatus() != null || mavContainer.isRequestHandled()) {
            disableContentCachingIfNecessary(webRequest);
            mavContainer.setRequestHandled(true);
            return;
        }
    } else if (StringUtils.hasText(getResponseStatusReason())) {
        mavContainer.setRequestHandled(true);
        return;
    }

    mavContainer.setRequestHandled(false);

    // ③ ★ 返回值处理（15 个 ReturnValueHandler）
    this.returnValueHandlers.handleReturnValue(returnValue, getReturnValueType(returnValue), mavContainer, webRequest);
}
```

**返回值处理器链**：

| 处理器 | 支持 |
|---|---|
| `ModelAndViewMethodReturnValueHandler` | `ModelAndView` |
| `ModelMethodProcessor` | `Model` |
| `ViewMethodReturnValueHandler` | `View` |
| `ResponseBodyEmitterReturnValueHandler` | `ResponseBodyEmitter`（SSE） |
| `StreamingResponseBodyReturnValueHandler` | `StreamingResponseBody` |
| `HttpEntityMethodProcessor` | `HttpEntity` / `ResponseEntity` |
| `HttpHeadersReturnValueHandler` | `HttpHeaders` |
| `CallableMethodReturnValueHandler` | `Callable`（异步） |
| `DeferredResultMethodReturnValueHandler` | `DeferredResult`（异步） |
| `AsyncTaskMethodReturnValueHandler` | `WebAsyncTask` |
| `ServletModelAttributeMethodProcessor` | `@ModelAttribute` |
| **`RequestResponseBodyMethodProcessor`** | **`@ResponseBody` / `@RestController`** |
| `ViewNameMethodReturnValueHandler` | `String`（视图名） |
| `MapMethodProcessor` | `Map` |

**关键**：

- **`@RestController` = `@Controller` + `@ResponseBody`** → 走 `RequestResponseBodyMethodProcessor` → `HttpMessageConverter`
- **`String` 返回值**：有 `@ResponseBody` → 直接写字符串；无 → 当视图名
- **`ResponseEntity`** → 可控制状态码和 header

### 2.7 `HttpMessageConverter`

```java
public interface HttpMessageConverter<T> {
    boolean canRead(Class<?> clazz, @Nullable MediaType mediaType);
    boolean canWrite(Class<?> clazz, @Nullable MediaType mediaType);
    List<MediaType> getSupportedMediaTypes();
    T read(Class<? extends T> clazz, HttpInputMessage inputMessage);
    void write(T t, @Nullable MediaType contentType, HttpOutputMessage outputMessage);
}
```

**默认注册**（`WebMvcConfigurationSupport.addDefaultHttpMessageConverters`）：

| Converter | 支持 |
|---|---|
| `ByteArrayHttpMessageConverter` | `byte[]` |
| `StringHttpMessageConverter` | `String` |
| `ResourceHttpMessageConverter` | `Resource` |
| `ResourceRegionHttpMessageConverter` | `ResourceRegion` |
| `SourceHttpMessageConverter` | `javax.xml.transform.Source` |
| `AllEncompassingFormHttpMessageConverter` | 表单 |
| **`MappingJackson2HttpMessageConverter`** | **JSON**（Jackson） |
| `MappingJackson2XmlHttpMessageConverter` | XML（需 `jackson-dataformat-xml`） |

**选择逻辑**：

```
canWrite(clazz, mediaType)
  ├─ ① 按 Accept 头选（客户端要什么）
  ├─ ② 按 @RequestMapping(produces=...) 选
  └─ ③ 按注册顺序（第一个匹配的赢）
```

**坑**：**`String` 返回值默认走 `StringHttpMessageConverter`**，`Content-Type` 是 `text/plain`，**中文乱码**（如果没设 `produces`）。

**修复**：

```java
@GetMapping(value = "/hello", produces = "text/plain;charset=UTF-8")
public String hello() { return "你好"; }
```

**或**（Spring Boot 默认已配置 `StringHttpMessageConverter` 的 `defaultCharset=UTF-8`，但仍建议显式 `produces`）。

### 2.8 拦截器 vs 过滤器

| | `Filter` | `Interceptor` |
|---|---|---|
| 规范 | **Servlet 规范** | **Spring MVC** |
| 作用范围 | **所有请求**（含静态资源、非 MVC） | **只拦截 `DispatcherServlet` 处理的请求** |
| 能否拿到 Bean | ❌（除非手动注入） | ✅（Spring 管理） |
| 能否拿到 `HandlerMethod` | ❌ | ✅（`HandlerMethod` 参数） |
| 能否改 `request`/`response` | ✅（包装） | ❌ |
| 执行时机 | **`DispatcherServlet` 之前** | **`DispatcherServlet` 内部** |
| 异常处理 | 需自己 `try-catch` | 可抛给 `HandlerExceptionResolver` |
| 典型用途 | 编码、CORS、TraceId、XSS、压缩 | 鉴权、日志、权限 |

**执行顺序**：

```
Filter.doFilter
  ├─ Filter1.before
  │   ├─ Filter2.before
  │   │   ├─ DispatcherServlet
  │   │   │   ├─ Interceptor1.preHandle
  │   │   │   │   ├─ Interceptor2.preHandle
  │   │   │   │   │   ├─ Controller
  │   │   │   │   │   ├─ Interceptor2.postHandle
  │   │   │   │   │   └─ Interceptor1.postHandle
  │   │   │   │   └─ Interceptor2.afterCompletion
  │   │   │   └─ Interceptor1.afterCompletion
  │   │   └─ Filter2.after
  │   └─ Filter1.after
```

**关键**：

- **`preHandle` 顺序执行，`postHandle` / `afterCompletion` 逆序执行**
- **`preHandle` 返回 `false`** → **不会执行 `postHandle`**，但**会执行已成功拦截器的 `afterCompletion`**

### 2.9 拦截器的三种注册方式

```java
// ① 实现 HandlerInterceptor
@Component
public class AuthInterceptor implements HandlerInterceptor {
    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        if (!(handler instanceof HandlerMethod)) {
            return true;   // 静态资源放行
        }
        // 鉴权
        return true;
    }
}

// ② 注册
@Configuration
public class WebConfig implements WebMvcConfigurer {
    @Autowired private AuthInterceptor authInterceptor;

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(authInterceptor)
                .addPathPatterns("/api/**")
                .excludePathPatterns("/api/login", "/api/public/**")
                .order(1);
    }
}

// ③ 或用 WebMvcRegistrations（修改 HandlerMapping）
```

**坑**：**`addPathPatterns` 的 `/**` 不含根路径**（`/api/**` 不匹配 `/api`），需要单独加 `/api`。

### 2.10 异常处理链路

```
Controller 抛异常
  ↓
DispatcherServlet.doDispatch catch → dispatchException
  ↓
processDispatchResult → processHandlerException
  ↓
遍历 HandlerExceptionResolver
  ├─ ExceptionHandlerExceptionResolver（@ExceptionHandler）★
  ├─ ResponseStatusExceptionResolver（@ResponseStatus）
  ├─ DefaultHandlerExceptionResolver（Spring 内置异常）
  └─ 都没处理 → 抛给容器 → 500 页面
```

**`ExceptionHandlerExceptionResolver`**：

```java
protected ModelAndView doResolveHandlerMethodException(HttpServletRequest request,
        HttpServletResponse response, HandlerMethod handlerMethod, Exception exception) {

    // ① 找 @ExceptionHandler 方法
    ServletInvocableHandlerMethod exceptionHandlerMethod = getExceptionHandlerMethod(handlerMethod, exception);
    if (exceptionHandlerMethod == null) {
        return null;
    }

    // ② 执行
    try {
        exceptionHandlerMethod.invokeAndHandle(webRequest, mavContainer, exception, handler, ...);
    } catch (Throwable invocationEx) {
        return null;
    }
    // ...
}
```

**`@ExceptionHandler` 的查找顺序**：

```
① 当前 Controller 的 @ExceptionHandler
② @ControllerAdvice 的 @ExceptionHandler（按 @Order）
③ 都没有 → 下一个 Resolver
```

**坑**：**`@ExceptionHandler` 里再抛异常 → 不会再被自己处理**（避免死循环），会走下一个 Resolver。

### 2.11 异步请求（`Callable` / `DeferredResult`）

```java
// ① Callable：Spring 用 TaskExecutor 执行
@GetMapping("/async")
public Callable<String> async() {
    return () -> {
        Thread.sleep(1000);
        return "done";
    };
}

// ② DeferredResult：手动控制
@GetMapping("/deferred")
public DeferredResult<String> deferred() {
    DeferredResult<String> dr = new DeferredResult<>(5000L);
    executor.execute(() -> {
        try {
            dr.setResult("done");
        } catch (Exception e) {
            dr.setErrorResult(e);
        }
    });
    return dr;
}
```

**流程**：

```
doDispatch
  → ha.handle() 返回 null，asyncManager.isConcurrentHandlingStarted() = true
  → return（Servlet 线程释放）
  → 异步线程完成 → dispatch 再次进来
  → doDispatch 第二次（mappedHandler 从 request attribute 恢复）
  → 正常渲染
```

**注意**：

- **异步请求会二次进入 `doDispatch`**（`WebAsyncManager` 用 `dispatch` 标记）
- **`preHandle` / `postHandle` 各执行两次**（`AsyncHandlerInterceptor` 有 `afterConcurrentHandlingStarted`）
- **`ThreadLocal` 丢失**（`RequestContextHolder` 在异步线程里为空）→ 需手动设置

### 2.12 `@ControllerAdvice` 的三种用法

```java
// ① 全局异常处理
@RestControllerAdvice
public class GlobalExceptionHandler {
    @ExceptionHandler(BizException.class)
    public Result<Void> handleBiz(BizException e) {
        return Result.fail(e.getCode(), e.getMessage());
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public Result<Void> handleValid(MethodArgumentNotValidException e) {
        String msg = e.getBindingResult().getFieldErrors().stream()
                .map(f -> f.getField() + ": " + f.getDefaultMessage())
                .collect(Collectors.joining("; "));
        return Result.fail(400, msg);
    }

    @ExceptionHandler(Exception.class)
    public Result<Void> handleAll(Exception e) {
        log.error("未捕获异常", e);
        return Result.fail(500, "系统繁忙");
    }
}

// ② 全局数据绑定
@ControllerAdvice
public class GlobalDataAdvice {
    @ModelAttribute
    public void addUser(Model model) {
        model.addAttribute("currentUser", UserContext.get());
    }
}

// ③ 全局数据预处理（@InitBinder）
@ControllerAdvice
public class GlobalBinderAdvice {
    @InitBinder
    public void initBinder(WebDataBinder binder) {
        binder.registerCustomEditor(Date.class, new CustomDateEditor(new SimpleDateFormat("yyyy-MM-dd"), true));
    }
}
```

**`@ControllerAdvice` 的过滤**：

```java
@RestControllerAdvice(basePackages = "com.example.api")   // 只对 api 包
@RestControllerAdvice(assignableTypes = OrderController.class)
@RestControllerAdvice(annotations = RestController.class)
```

---

## 3. 正确用法

### 3.1 标准 Controller

```java
@RestController
@RequestMapping("/api/v1/orders")
@RequiredArgsConstructor
@Validated
public class OrderController {

    private final OrderService orderService;

    @GetMapping("/{id}")
    public Result<OrderVO> detail(@PathVariable Long id) {
        return Result.ok(orderService.getById(id));
    }

    @GetMapping
    public Result<PageResult<OrderVO>> page(@Valid OrderQuery query) {
        return Result.ok(orderService.page(query));
    }

    @PostMapping
    public Result<Long> create(@RequestBody @Valid CreateOrderCmd cmd) {
        return Result.ok(orderService.create(cmd));
    }

    @PutMapping("/{id}/status")
    public Result<Void> updateStatus(@PathVariable Long id,
                                     @RequestParam OrderStatus status) {
        orderService.updateStatus(id, status);
        return Result.ok();
    }
}
```

### 3.2 统一响应

```java
@Data
public class Result<T> {
    private int code;
    private String message;
    private T data;
    private long timestamp = System.currentTimeMillis();

    public static <T> Result<T> ok(T data) { ... }
    public static <T> Result<T> fail(int code, String msg) { ... }
}
```

**`ResponseBodyAdvice` 自动包装**：

```java
@RestControllerAdvice
public class ResponseWrapper implements ResponseBodyAdvice<Object> {
    @Override
    public boolean supports(MethodParameter returnType, Class<? extends HttpMessageConverter<?>> converterType) {
        return !Result.class.isAssignableFrom(returnType.getParameterType());
    }

    @Override
    public Object beforeBodyWrite(Object body, MethodParameter returnType, MediaType selectedContentType,
                                  Class<? extends HttpMessageConverter<?>> selectedConverterType,
                                  ServerHttpRequest request, ServerHttpResponse response) {
        return Result.ok(body);
    }
}
```

**坑**：**`String` 返回值 + `ResponseBodyAdvice`** → 包装成 `Result` 后 `StringHttpMessageConverter` 会 `ClassCastException`。

**修复**：`supports` 里排除 `String`，或加 `MappingJackson2HttpMessageConverter` 优先级。

### 3.3 参数校验

```java
@Data
public class CreateOrderCmd {
    @NotNull(message = "商品ID不能为空")
    private Long skuId;

    @Min(value = 1, message = "数量至少为 1")
    @Max(value = 999, message = "数量最多 999")
    private Integer quantity;

    @NotBlank(message = "收货人不能为空")
    @Size(max = 32, message = "收货人最多 32 字")
    private String receiver;

    @Pattern(regexp = "^1[3-9]\\d{9}$", message = "手机号格式错误")
    private String phone;

    @Valid   // ★ 嵌套校验
    @NotEmpty
    private List<OrderItem> items;
}
```

**`@Valid` vs `@Validated`**：

| | `@Valid`（JSR-303） | `@Validated`（Spring） |
|---|---|---|
| 来源 | `javax.validation` | `org.springframework.validation.annotation` |
| 分组 | ❌ | ✅（`groups`） |
| 嵌套 | ✅ | ✅ |
| 方法级校验 | ❌ | ✅（类上 `@Validated` + 方法参数 `@NotNull`） |

**`@Validated` 分组**：

```java
public interface Create {}
public interface Update {}

@Data
public class OrderCmd {
    @Null(groups = Create.class)
    @NotNull(groups = Update.class)
    private Long id;

    @NotBlank(groups = {Create.class, Update.class})
    private String name;
}

@PostMapping
public Result<Void> create(@RequestBody @Validated(Create.class) OrderCmd cmd) { }
```

**方法级校验**：

```java
@RestController
@Validated   // ★ 类上必须有
public class UserController {
    @GetMapping("/users/{id}")
    public Result<User> get(@PathVariable @Min(1) Long id) { }
}
```

**坑**：**方法级校验失败抛 `ConstraintViolationException`**，**`@RequestBody` 校验失败抛 `MethodArgumentNotValidException`**，**`@RequestParam` 校验失败抛 `BindException`**。需要分别处理。

### 3.4 全局异常处理器

```java
@RestControllerAdvice
@Slf4j
public class GlobalExceptionHandler {

    @ExceptionHandler(BizException.class)
    public ResponseEntity<Result<Void>> handleBiz(BizException e) {
        return ResponseEntity.status(e.getHttpStatus())
                .body(Result.fail(e.getCode(), e.getMessage()));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<Result<Void>> handleValid(MethodArgumentNotValidException e) {
        String msg = e.getBindingResult().getFieldErrors().stream()
                .map(f -> f.getDefaultMessage())
                .collect(Collectors.joining("; "));
        return ResponseEntity.badRequest().body(Result.fail(400, msg));
    }

    @ExceptionHandler(ConstraintViolationException.class)
    public ResponseEntity<Result<Void>> handleConstraint(ConstraintViolationException e) {
        String msg = e.getConstraintViolations().stream()
                .map(ConstraintViolation::getMessage)
                .collect(Collectors.joining("; "));
        return ResponseEntity.badRequest().body(Result.fail(400, msg));
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<Result<Void>> handleUnreadable(HttpMessageNotReadableException e) {
        return ResponseEntity.badRequest().body(Result.fail(400, "请求体格式错误"));
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<Result<Void>> handleAll(Exception e) {
        log.error("未捕获异常", e);
        return ResponseEntity.status(500).body(Result.fail(500, "系统繁忙"));
    }
}
```

### 3.5 自定义参数解析器

```java
// ① 注解
@Target(ElementType.PARAMETER)
@Retention(RetentionPolicy.RUNTIME)
public @interface CurrentUser { }

// ② 解析器
@Component
public class CurrentUserArgumentResolver implements HandlerMethodArgumentResolver {
    @Override
    public boolean supportsParameter(MethodParameter parameter) {
        return parameter.hasParameterAnnotation(CurrentUser.class)
                && User.class.isAssignableFrom(parameter.getParameterType());
    }

    @Override
    public Object resolveArgument(MethodParameter parameter, ModelAndViewContainer mavContainer,
                                  NativeWebRequest webRequest, WebDataBinderFactory binderFactory) {
        String token = webRequest.getHeader("Authorization");
        return userService.parseToken(token);
    }
}

// ③ 注册
@Configuration
public class WebConfig implements WebMvcConfigurer {
    @Autowired private CurrentUserArgumentResolver resolver;

    @Override
    public void addArgumentResolvers(List<HandlerMethodArgumentResolver> resolvers) {
        resolvers.add(resolver);
    }
}

// ④ 使用
@GetMapping("/me")
public Result<User> me(@CurrentUser User user) {
    return Result.ok(user);
}
```

### 3.6 生产配置清单

```
□ DispatcherServlet 的 mapping 是否为 /（而非 /*）
□ 静态资源是否被 Interceptor 拦截（should exclude）
□ 拦截器的 addPathPatterns 是否漏了根路径
□ @RequestBody 是否被 Filter 读过（需 ContentCachingRequestWrapper）
□ 全局异常是否覆盖 MethodArgumentNotValidException
□ 是否有 @ControllerAdvice 顺序问题（@Order）
□ 异步请求的 ThreadLocal 是否传递
□ 拦截器异常是否被正确处理
□ 是否有 CORS 预检请求被拦截
□ 日志是否打印了 traceId
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Spring 2.5 | 注解驱动（`@Controller` / `@RequestMapping`） |
| Spring 3.0 | `@ResponseBody` / `@RequestBody` |
| Spring 3.1 | `@ControllerAdvice` |
| Spring 4.0 | `@RestController` |
| Spring 5.0 | 响应式（WebFlux）、`PathPatternParser`（5.3 默认） |
| Spring 5.3 | **`PathPatternParser` 成为默认**（`/order/**` 可匹配 `/order`） |
| Spring 6.0 | `jakarta.servlet`；`PathPatternParser` 默认 |
| Spring 6.1 | `@HttpExchange` |

---

## 5. 对比与选型

### 5.1 Filter vs Interceptor vs AOP

| | Filter | Interceptor | AOP |
|---|---|---|---|
| 层级 | Servlet 容器 | Spring MVC | Spring Bean |
| 范围 | 所有请求 | MVC 请求 | 方法调用 |
| 拿 Bean | ❌ | ✅ | ✅ |
| 拿 `HandlerMethod` | ❌ | ✅ | ✅（`ProceedingJoinPoint`） |
| 改 `request`/`response` | ✅ | ❌ | ❌ |
| 典型 | 编码/CORS/TraceId | 鉴权/日志 | 事务/缓存/限流 |

**选择**：

```
需要改 request/response（如 body 缓存、压缩）→ Filter
需要 HandlerMethod 信息（如权限注解）→ Interceptor
需要方法级拦截（非 HTTP）→ AOP
```

### 5.2 `@RequestBody` vs `@ModelAttribute`

| | `@RequestBody` | `@ModelAttribute`（或无注解 POJO） |
|---|---|---|
| 数据来源 | **body** | query / form |
| Content-Type | `application/json` | `application/x-www-form-urlencoded` / `multipart` |
| 转换器 | `HttpMessageConverter` | `WebDataBinder` |
| 校验 | `@Valid` → `MethodArgumentNotValidException` | `@Valid` → `BindException` |
| 文件上传 | ❌（不能混） | ✅ |

### 5.3 `Callable` vs `DeferredResult` vs `WebFlux`

| | `Callable` | `DeferredResult` | WebFlux |
|---|---|---|---|
| 线程模型 | Servlet 异步（线程池） | 同左 | **事件循环（Netty）** |
| 复杂度 | 低 | 中 | 高 |
| 适用 | 简单异步 | 长轮询/回调 | 高并发 IO 密集 |

---

## 6. 常见坑

### 6.1 坑一：404 但 Controller 明明有

**排查顺序**：

```
① 请求有没有到 DispatcherServlet？（Filter 里打日志）
② contextPath 对不对？（server.servlet.context-path）
③ @RequestMapping 的路径拼起来对不对？（类 + 方法）
④ 有没有 @ResponseBody / @RestController？
⑤ HandlerMapping 里有没有这个 mapping？（actuator /mappings）
⑥ 有没有被其他 HandlerMapping 抢先匹配？
```

### 6.2 坑二：`@RequestBody` 读不到（被 Filter 读了）

```java
public class LogFilter implements Filter {
    public void doFilter(...) {
        String body = IOUtils.toString(request.getInputStream());   // ❌ 流被消费
        chain.doFilter(request, response);
    }
}
```

**修复**：

```java
ContentCachingRequestWrapper wrapped = new ContentCachingRequestWrapper(request);
chain.doFilter(wrapped, response);
// 之后 wrapped.getContentAsByteArray()
```

**但**：**`ContentCachingRequestWrapper` 在 `doFilter` 之后才有缓存**（因为是 `read` 时才缓存）。

**更彻底**：自定义 `HttpServletRequestWrapper`，在 `getInputStream` 时读一次缓存到 `byte[]`。

### 6.3 坑三：`String` 返回值中文乱码

见 2.7。**加 `produces = "text/plain;charset=UTF-8"`**。

### 6.4 坑四：拦截器 `preHandle` 返回 `false` 但没写响应

```java
public boolean preHandle(...) {
    if (!auth) {
        return false;   // ❌ 客户端收到空响应（200 但 body 空）
    }
    return true;
}
```

**修复**：返回 `false` 前写响应（`response.setStatus(401); response.getWriter().write(...)`）。

### 6.5 坑五：拦截器里抛异常

```java
public boolean preHandle(...) {
    throw new BizException("未登录");   // ⚠️ 会被 HandlerExceptionResolver 处理吗？
}
```

**答案**：**`preHandle` 抛异常会被 `doDispatch` 的 `catch` 捕获** → 走 `processDispatchResult` → `HandlerExceptionResolver` → **`@ExceptionHandler` 能处理**。

**但**：**`afterCompletion` 抛异常** → 只打日志，不影响响应。

### 6.6 坑六：`@ControllerAdvice` 不生效

**原因**：

```
① 没在 Spring 扫描范围（@SpringBootApplication 的包外）
② 用了 @ControllerAdvice 但方法是 @ResponseBody 才返回 JSON
③ 异常类型不匹配（父类 Exception 的 handler 会兜底，但子类优先）
④ 异常被 Filter 拦截（Filter 里的异常不会进 DispatcherServlet）
```

### 6.7 坑七：`@ExceptionHandler` 顺序

```java
@ExceptionHandler(Exception.class)      // 兜底
@ExceptionHandler(BizException.class)   // 具体
```

**规则**：**Spring 按「继承深度」选最近的**，与声明顺序无关。

### 6.8 坑八：`@Valid` 不生效

**原因**：

```
① 没加 @Valid / @Validated
② 参数不是 @RequestBody / @ModelAttribute（如 @RequestParam 单参数）
③ 嵌套对象没加 @Valid
④ 缺少 spring-boot-starter-validation 依赖
⑤ 用了 @Validated 但分组不对
```

### 6.9 坑九：`@PathVariable` 中文乱码

**原因**：Tomcat 的 URI 编码（`URIEncoding`，Tomcat 8+ 默认 UTF-8）。

**修复**：

```yaml
server:
  tomcat:
    uri-encoding: UTF-8
```

**或**：**URL 编码后再传**（`encodeURIComponent`）。

### 6.10 坑十：静态资源被拦截器拦截

```java
registry.addInterceptor(authInterceptor).addPathPatterns("/**");   // ❌ 连静态资源也拦
```

**修复**：

```java
registry.addInterceptor(authInterceptor)
        .addPathPatterns("/api/**")
        .excludePathPatterns("/static/**", "/favicon.ico", "/error");
```

### 6.11 坑十一：`@Transactional` 在 Controller 上

**不推荐**：Controller 只做参数转换，事务应在 Service。

### 6.12 坑十二：异步请求丢失 `RequestContextHolder`

```java
@GetMapping("/async")
public Callable<String> async() {
    RequestAttributes attrs = RequestContextHolder.getRequestAttributes();
    return () -> {
        // ❌ 这里 attrs 可能在子线程无效（如果是 ThreadLocal 传递问题）
        RequestContextHolder.setRequestAttributes(attrs, true);   // 需手动设置
        // ...
    };
}
```

**Spring 的处理**：`WebAsyncManager` 会**自动复制 `RequestAttributes`** 到异步线程（`inheritable` 方式）。

**但**：**自定义的 `ThreadLocal`（如 `UserContext`）不会自动传递**，需手动处理（`TaskDecorator`）。

### 6.13 坑十三：`@RequestMapping` 路径重复

```
Ambiguous mapping. Cannot map 'orderController' method ... to {...}: There is already 'xxxController' method ... mapped.
```

**原因**：两个方法映射到同一路径 + 方法。

**修复**：检查 `@GetMapping` / `@PostMapping` 是否重复。

### 6.14 坑十四：`consumes` / `produces` 不匹配

```java
@PostMapping(value = "/order", consumes = "application/json")
public Result create(@RequestBody OrderCmd cmd) { }
```

**客户端发 `text/plain`** → `415 Unsupported Media Type`。

### 6.15 坑十五：`MultipartFile` 上传大小限制

```yaml
spring:
  servlet:
    multipart:
      max-file-size: 10MB
      max-request-size: 100MB
```

**超限异常**：`MaxUploadSizeExceededException`（需 `@ExceptionHandler` 处理）。

---

## 7. 自测

### 概念问

1. `DispatcherServlet` 的九大组件分别是什么？
2. 一次请求从 Tomcat 到 Controller 的完整链路？
3. `HandlerMapping` 怎么找 handler？

### 对比问

4. `Filter` / `Interceptor` / `AOP` 的区别和选择？
5. `@RequestBody` 和无注解 POJO 的区别？
6. `Callable` / `DeferredResult` / WebFlux 的区别？

### 场景问

7. 「接口 404，但 Controller 有 `@GetMapping`」——怎么排查？
8. 「`@RequestBody` 拿到的对象全是 null」——可能原因？
9. 「拦截器 `preHandle` 返回 false，前端收到空响应」——怎么修？

### 参考答案要点

1. `HandlerMapping`、`HandlerAdapter`、`HandlerExceptionResolver`、`ViewResolver`、`RequestToViewNameTranslator`、`LocaleResolver`、`ThemeResolver`、`MultipartResolver`、`FlashMapManager`。
2. Tomcat `CoyoteAdapter` → `StandardWrapperValve` → `ApplicationFilterChain`（Filter 链）→ `DispatcherServlet.service` → `FrameworkServlet.processRequest` → `doService` → `doDispatch` → `getHandler` → `getHandlerAdapter` → `applyPreHandle` → `ha.handle`（参数解析 + 反射调用 + 返回值处理）→ `applyPostHandle` → `processDispatchResult`（异常处理 + 渲染）→ `triggerAfterCompletion`。
3. `RequestMappingHandlerMapping.getHandlerInternal` → `initLookupPath` 拿路径 → `lookupHandlerMethod`：先精确匹配（`directPathMatches`），没有再遍历所有（含通配符），用 `MatchComparator` 排序取最优，相同排序则抛 `Ambiguous`。
4. `Filter`：Servlet 规范，所有请求，可改 request/response，不能拿 Bean；`Interceptor`：Spring MVC，只拦 MVC 请求，能拿 `HandlerMethod`，能拿 Bean；`AOP`：方法级，与 HTTP 无关。改 request/response 用 Filter，需 handler 信息用 Interceptor，方法级拦截用 AOP。
5. `@RequestBody`：读 body，`HttpMessageConverter`（Jackson）反序列化，`Content-Type: application/json`；无注解 POJO：从 query/form 绑定，`WebDataBinder`，`Content-Type: x-www-form-urlencoded`。
6. `Callable`：Spring 用 `TaskExecutor` 执行，简单；`DeferredResult`：手动 `setResult`，适合长轮询/回调；WebFlux：Netty 事件循环，非阻塞，适合高并发 IO。
7. ① 请求是否到 `DispatcherServlet`（Filter 打日志）；② `contextPath`；③ 类 + 方法路径拼接；④ 是否 `@RestController`；⑤ actuator `/mappings` 看注册情况；⑥ 是否有其他 mapping 抢先匹配；⑦ 是否被 `PathPatternParser` 的行为差异影响。
8. ① 请求 `Content-Type` 不是 `application/json`；② body 为空；③ 字段名不匹配（Jackson 默认按字段名，需 `@JsonProperty`）；④ 被 Filter 提前消费了流；⑤ 反序列化失败但被吞了异常（看 `HttpMessageNotReadableException`）；⑥ 类没有无参构造器 + 没有 `@JsonCreator`。
9. 返回 `false` 前必须写响应：`response.setStatus(401)` + `response.setContentType("application/json")` + `response.getWriter().write(...)`。或者抛异常让 `HandlerExceptionResolver` 处理。

---

## 8. 延伸阅读

- 上一章：AOP 原理与代理
- 下一章：参数绑定与返回值处理
- Spring 官方文档「DispatcherServlet」
- 《Spring 揭秘》第 7 章
- 本卷第 1 章：Servlet 规范
- 本卷第 2 章：Tomcat 架构

---

**下一章** → [第 7 章 · 参数绑定与返回值处理](07-参数绑定与返回值处理.md)