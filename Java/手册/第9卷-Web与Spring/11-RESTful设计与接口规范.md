# 第 11 章 · RESTful 设计与接口规范

> **一句话结论**：**REST 不是「URL 用名词 + 用 GET/POST」，而是「用 HTTP 的语义表达资源的状态转移」**。
> **核心三件事**：**资源用名词（`/orders`）、动作交给 HTTP 方法（`GET`/`POST`/`PUT`/`PATCH`/`DELETE`）、结果交给状态码（`2xx`/`4xx`/`5xx`）**。
> **工程上最重要的不是「纯不纯」，而是「一致」**——**同一个项目里所有接口用同一套规则**，比「符合 RFC」更有价值。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. HTTP 方法与幂等性 | 本卷第 1 章 |
| 2. HTTP 状态码语义 | 本卷第 1 章 |
| 3. `@RequestMapping` / `@GetMapping` | 本卷第 6 章 |
| 4. `ResponseEntity` | 本卷第 7 章 |

---

## 1. 它解决什么问题

### 1.1 反例：一个典型的「伪 REST」接口

```java
// ❌ 典型反例
@PostMapping("/getOrderById")            // 查询用 POST
@PostMapping("/deleteOrder")             // 删除用 POST + 动词
@PostMapping("/updateOrderStatus")       // 更新用 POST + 动词
@GetMapping("/order/list")               // 名词单数
@GetMapping("/getUserOrderList")         // 动词 + 驼峰
@PostMapping("/order/create")            // 路径里有动词
```

**问题**：

| 问题 | 后果 |
|---|---|
| URL 里有动词 | 无法用 HTTP 方法表达语义；无法用缓存、网关策略 |
| 查询用 `POST` | 无法被浏览器/CDN/网关缓存；无法直接分享链接 |
| 名词单复数混用 | 不知道 `/order` 和 `/orders` 是不是同一资源 |
| 驼峰路径 | 大小写敏感（部分代理会把 URL 转小写）→ 404 |
| 状态码全 200 | 监控看不出错误率；网关无法按状态码做策略 |

### 1.2 REST 的四层成熟度（Richardson Maturity Model）

```
Level 0：一个 URL + 一个方法（SOAP / XML-RPC）
   POST /api  { "method": "getOrder", "params": {...} }

Level 1：资源（多个 URL）
   POST /orders/1/get

Level 2：HTTP 方法 + 状态码（★ 大多数团队的目标）
   GET    /orders/1        → 200
   DELETE /orders/1        → 204
   POST   /orders          → 201 + Location

Level 3：超媒体（HATEOAS，返回里带下一步的链接）
   { "id": 1, "_links": { "cancel": { "href": "/orders/1/cancel" } } }
```

**结论**：**做到 Level 2 就够了**。Level 3 在国内几乎没人用（前端不愿意解析）。

### 1.3 本章要解决的问题

```
① URL 怎么设计（资源、层级、命名）
② HTTP 方法怎么选（语义 + 幂等 + 安全）
③ 状态码怎么选（200/201/204/400/401/403/404/409/422/429/500）
④ 统一响应体怎么设计（code / message / data / traceId）
⑤ 错误码怎么分段（业务码 vs HTTP 码）
⑥ 分页、排序、过滤、字段裁剪
⑦ 版本化（URL / Header / 参数）
⑧ 批量操作、异步任务、文件上传
```

---

## 2. 核心原理

### 2.1 资源命名规则

```
① 用名词，不用动词
   ✅ GET  /orders/1
   ❌ GET  /getOrder?id=1

② 用复数，不用单数
   ✅ /orders/1
   ❌ /order/1

③ 层级用路径，不用参数
   ✅ GET /orders/1/items
   ❌ GET /items?orderId=1        （查询可以，但层级资源用路径更清晰）

④ 用 kebab-case，不用 camelCase / snake_case
   ✅ /order-items
   ❌ /orderItems
   ❌ /order_items

⑤ 不用文件扩展名
   ✅ /orders/1
   ❌ /orders/1.json

⑥ 不用尾斜杠
   ✅ /orders
   ❌ /orders/
```

**为什么不用驼峰**：**URL 路径大小写敏感**（RFC 3986），但**部分代理/网关会规范化**（转小写），驼峰会变成 `/getuserorderlist`。

**为什么不用尾斜杠**：`/orders` 和 `/orders/` 在 Spring 6 里**不等价**（`useTrailingSlashMatch` 已移除），会导致 404。

### 2.2 URL 层级设计

```
/orders                      订单集合
/orders/{id}                 单个订单
/orders/{id}/items           订单的明细集合
/orders/{id}/items/{itemId}  单个明细
/orders/{id}/status          订单的状态（子资源）
/users/{id}/orders           用户的订单集合
```

**什么时候用「子资源」，什么时候用「查询参数」**？

| 关系 | 用法 | 示例 |
|---|---|---|
| **组合（composition）**：子资源不能独立存在 | **路径** | `/orders/1/items` |
| **聚合（aggregation）**：子资源可独立存在 | **查询参数** | `/orders?userId=1` |
| **过滤** | **查询参数** | `/orders?status=PAID` |
| **深层嵌套**（> 2 层） | **拍平** | `/order-items?orderId=1` |

**规则**：**嵌套不超过 2 层**。

```
✅ /orders/1/items
❌ /users/1/orders/2/items/3/reviews
✅ /order-items/3/reviews
```

### 2.3 HTTP 方法的语义

| 方法 | 语义 | 安全 | 幂等 | 有 body | 典型状态码 |
|---|---|---|---|---|---|
| `GET` | 查询 | ✅ | ✅ | ❌ | `200` |
| `HEAD` | 查元数据 | ✅ | ✅ | ❌ | `200` |
| `POST` | 创建 / 非幂等操作 | ❌ | ❌ | ✅ | `201` / `200` |
| `PUT` | **全量**替换 | ❌ | ✅ | ✅ | `200` / `204` |
| `PATCH` | **部分**更新 | ❌ | ❌（不一定） | ✅ | `200` / `204` |
| `DELETE` | 删除 | ❌ | ✅ | 可选 | `204` / `200` |

**安全（safe）**：**不改变服务端状态**（`GET` / `HEAD` / `OPTIONS`）。

**幂等（idempotent）**：**执行 1 次和执行 N 次，服务端最终状态相同**。

```
GET    /orders/1    执行 100 次，订单不变              → 幂等
PUT    /orders/1    body 是完整订单，执行 100 次结果相同 → 幂等
DELETE /orders/1    第一次删了，第二次 404              → 幂等（最终状态相同）
POST   /orders      执行 100 次，创建 100 个订单        → 不幂等
PATCH  /orders/1    {"status":"PAID"} 执行 100 次      → 看实现，一般视为不幂等
```

**坑**：**`DELETE` 是幂等的，但第二次返回 `404`**。

```java
// ① 严格：第二次 404（推荐，语义准确）
@DeleteMapping("/{id}")
public ResponseEntity<Void> delete(@PathVariable Long id) {
    boolean deleted = orderService.delete(id);
    return deleted ? ResponseEntity.noContent().build() : ResponseEntity.notFound().build();
}

// ② 宽容：第二次也 204（客户端友好，但掩盖了「资源不存在」）
@DeleteMapping("/{id}")
public ResponseEntity<Void> delete(@PathVariable Long id) {
    orderService.deleteIfExists(id);
    return ResponseEntity.noContent().build();
}
```

### 2.4 `PUT` vs `PATCH`

```java
// PUT：全量替换（客户端必须传完整对象）
@PutMapping("/{id}")
public ResponseEntity<OrderVO> replace(@PathVariable Long id, @RequestBody @Valid OrderCmd cmd) {
    // ★ 未传的字段会被置为 null（或默认值）
    return ResponseEntity.ok(orderService.replace(id, cmd));
}

// PATCH：部分更新（只传要改的字段）
@PatchMapping("/{id}")
public ResponseEntity<OrderVO> patch(@PathVariable Long id, @RequestBody Map<String, Object> patch) {
    return ResponseEntity.ok(orderService.patch(id, patch));
}
```

| | `PUT` | `PATCH` |
|---|---|---|
| 语义 | **替换整个资源** | **修改部分字段** |
| 客户端要求 | 必须传完整对象 | 只传改动字段 |
| 未传字段 | **置为 null / 默认值** | **保持不变** |
| 幂等 | ✅ | ❌（理论上） |
| 实现难度 | 简单（整体覆盖） | 复杂（需区分「null」和「未传」） |

**`PATCH` 的坑**：**Java 无法区分「字段为 null」和「字段未传」**。

```java
// ❌ 无法区分
public class PatchCmd {
    private String status;   // null 表示「不改」还是「改成 null」？
}
```

**解决方案**：

```java
// ① 用 Optional 包装（Jackson 支持 Jdk8Module）
public class PatchCmd {
    private Optional<String> status = Optional.empty();   // empty = 不改
}

// ② 用 JSON Merge Patch（RFC 7386）
@PatchMapping(value = "/{id}", consumes = "application/merge-patch+json")
public ResponseEntity<OrderVO> mergePatch(@PathVariable Long id, @RequestBody JsonNode patch) {
    return ResponseEntity.ok(orderService.mergePatch(id, patch));
}

// ③ 用 JSON Patch（RFC 6902，操作列表）
// [{"op":"replace","path":"/status","value":"PAID"}]
```

**实践建议**：**国内项目 90% 用 `PUT` 做全量更新**。要用 `PATCH` 就明确约定「未传 = 不改」并统一实现。

### 2.5 状态码的选择

**成功类**：

| 码 | 场景 |
|---|---|
| `200 OK` | 查询成功、更新成功（返回 body） |
| `201 Created` | **创建成功**（必须带 `Location` header） |
| `202 Accepted` | **异步任务已接受**（返回任务 ID） |
| `204 No Content` | 成功但无 body（`DELETE`、`PUT` 无返回） |
| `206 Partial Content` | 断点续传 / Range 请求 |

**重定向类**：

| 码 | 场景 |
|---|---|
| `301` | 永久重定向（域名迁移） |
| `302` / `307` | 临时重定向（`307` 保留方法） |
| `304 Not Modified` | 缓存有效（配合 `ETag` / `If-None-Match`） |

**客户端错误类**：

| 码 | 场景 | 常见误用 |
|---|---|---|
| `400 Bad Request` | 参数格式错（JSON 解析失败、类型不匹配） | ❌ 用来表示「业务校验失败」 |
| `401 Unauthorized` | **未认证**（没登录 / token 无效） | ❌ 与 `403` 混用 |
| `403 Forbidden` | **已认证但无权限** | ❌ 用来表示「未登录」 |
| `404 Not Found` | 资源不存在 | ❌ 用来表示「接口不存在」（应区分） |
| `405 Method Not Allowed` | 方法不支持 | — |
| `406 Not Acceptable` | `Accept` 不支持 | — |
| `409 Conflict` | **状态冲突**（重复创建、版本冲突、乐观锁失败） | ❌ 用来表示「参数非法」 |
| `410 Gone` | 资源已永久删除 | — |
| `412 Precondition Failed` | `If-Match` 失败（乐观锁） | — |
| `415 Unsupported Media Type` | `Content-Type` 不支持 | — |
| `422 Unprocessable Entity` | **参数格式对但语义错**（校验失败） | 国内少用，多用 `400` |
| `429 Too Many Requests` | **限流** | 必须带 `Retry-After` |

**服务端错误类**：

| 码 | 场景 |
|---|---|
| `500 Internal Server Error` | 未捕获异常 |
| `502 Bad Gateway` | 上游返回无效响应 |
| `503 Service Unavailable` | 服务不可用（熔断 / 过载） |
| `504 Gateway Timeout` | 上游超时 |

**`401` vs `403` 的经典混淆**：

```
401 Unauthorized：我不知道你是谁 → 请先登录
                  响应头必须带 WWW-Authenticate: Bearer

403 Forbidden：我知道你是谁，但你不能做这个 → 别试了
               重新登录也没用
```

**`400` vs `422`**：

```
400：请求本身有问题（JSON 语法错、类型不匹配、缺必填字段）
422：请求格式正确，但业务语义不通过（库存不足、状态不允许）

国内实践：统一用 400 + 业务错误码，更简单
```

### 2.6 统一响应体的设计

```java
// 流派 A：HTTP 状态码 + 统一 body（推荐）
HTTP/1.1 200 OK
{ "code": 0, "message": "success", "data": { ... }, "traceId": "abc123" }

// 流派 B：永远 200 + body 里的 code 表示结果（国内常见）
HTTP/1.1 200 OK
{ "code": 40001, "message": "库存不足", "data": null, "traceId": "abc123" }
```

| | 流派 A（HTTP 码有意义） | 流派 B（永远 200） |
|---|---|---|
| 网关/监控 | ✅ 能按状态码统计错误率 | ❌ 全是 200，看不出错误 |
| 浏览器缓存 | ✅ 4xx 不缓存 | ❌ 错误响应被缓存 |
| CDN | ✅ 按状态码分流 | ❌ 无法分流 |
| 前端处理 | 需判断 `res.ok` | 只看 `code` |
| 重试策略 | ✅ 5xx 可重试，4xx 不重试 | ❌ 无法区分 |
| 国内现状 | 逐渐成为主流 | 历史遗留多 |

**推荐：流派 A + 业务码**：

```java
@Data
public class Result<T> {
    /** 0 = 成功；非 0 = 业务错误码 */
    private int code;
    private String message;
    private T data;
    private String traceId;
    private long timestamp = System.currentTimeMillis();

    public static <T> Result<T> ok(T data) { ... }
    public static <T> Result<T> fail(int code, String msg) { ... }
}
```

```java
@GetMapping("/{id}")
public ResponseEntity<Result<OrderVO>> detail(@PathVariable Long id) {
    return orderService.find(id)
            .map(o -> ResponseEntity.ok(Result.ok(o)))
            .orElseGet(() -> ResponseEntity.status(404)
                    .body(Result.fail(40400, "订单不存在")));
}
```

### 2.7 错误码设计

**分段规则**：

```
0            成功
1xxxx        通用错误（参数、认证、权限）
2xxxx        用户域
3xxxx        订单域
4xxxx        商品域
5xxxx        支付域
9xxxx        系统错误
```

| 码 | HTTP | 含义 |
|---|---|---|
| `0` | 200 | 成功 |
| `10001` | 400 | 参数校验失败 |
| `10002` | 401 | 未登录 |
| `10003` | 403 | 无权限 |
| `10004` | 429 | 请求过于频繁 |
| `20001` | 404 | 用户不存在 |
| `30001` | 404 | 订单不存在 |
| `30002` | 409 | 订单状态不允许此操作 |
| `30003` | 409 | 库存不足 |
| `90001` | 500 | 系统内部错误 |
| `90002` | 503 | 依赖服务不可用 |

**设计原则**：

```
① 可读：看码能猜到域（3xxxx = 订单）
② 稳定：一旦发布不改码（前端可能硬编码）
③ 唯一：全局不重复
④ 有文档：每个码有「含义 + 处理建议」
⑤ 可定位：配合 traceId 能查到具体请求
```

```java
public enum ErrorCode {
    PARAM_INVALID(10001, 400, "参数校验失败"),
    UNAUTHORIZED(10002, 401, "未登录"),
    FORBIDDEN(10003, 403, "无权限"),
    ORDER_NOT_FOUND(30001, 404, "订单不存在"),
    ORDER_STATUS_INVALID(30002, 409, "订单状态不允许此操作"),
    SYSTEM_ERROR(90001, 500, "系统内部错误");

    private final int code;
    private final int httpStatus;
    private final String message;
}

public class BizException extends RuntimeException {
    private final ErrorCode errorCode;
    private final Object[] args;

    public BizException(ErrorCode code, Object... args) {
        super(code.getMessage());
        this.errorCode = code;
        this.args = args;
    }
}
```

### 2.8 分页设计

```java
// ① 偏移分页（offset / limit）—— 最常用
GET /orders?page=1&size=20
// 缺点：深分页慢（LIMIT 1000000, 20）；数据变动时会重复/漏

// ② 游标分页（cursor / seek）—— 大数据量
GET /orders?lastId=1000&size=20
// 优点：O(1)；缺点：不能跳页

// ③ 键集分页（keyset）—— 用索引列
GET /orders?createdAtLt=2024-01-01T10:00:00&size=20
```

```java
@Data
public class PageResult<T> {
    private List<T> records;
    private long total;        // 总条数（count 查询）
    private int page;
    private int size;
    private int pages;         // 总页数
    private String nextCursor; // 游标分页用
}
```

**HTTP Header 方案**（更 RESTful）：

```java
@GetMapping("/orders")
public ResponseEntity<List<OrderVO>> list(@Valid OrderQuery q) {
    Page<OrderVO> page = orderService.page(q);
    return ResponseEntity.ok()
            .header("X-Total-Count", String.valueOf(page.getTotal()))
            .header("X-Page", String.valueOf(q.getPage()))
            .header("X-Page-Size", String.valueOf(q.getSize()))
            .header("Link", buildLinkHeader(q, page.getPages()))   // RFC 5988
            .body(page.getRecords());
}
```

```
Link: <https://api.example.com/orders?page=3&size=20>; rel="next",
      <https://api.example.com/orders?page=1&size=20>; rel="first",
      <https://api.example.com/orders?page=10&size=20>; rel="last"
```

**实践建议**：**国内用 `PageResult` 包装**（前端更习惯），`Link` header 了解即可。

### 2.9 排序与过滤

```java
// 排序：sort=createTime,desc 或 sort=-createTime
GET /orders?sort=createTime,desc&sort=id,asc

// 过滤：字段名直接作为参数
GET /orders?status=PAID&userId=1&minAmount=100

// 范围过滤
GET /orders?createdAtGte=2024-01-01&createdAtLt=2024-02-01

// 操作符后缀（语义清晰）
GET /orders?idGt=100&amountLte=1000

// 字段裁剪
GET /orders?fields=id,status,amount
```

```java
@Data
public class OrderQuery extends PageQuery {
    private OrderStatus status;
    private Long userId;
    private BigDecimal minAmount;

    @DateTimeFormat(iso = DateTimeFormat.ISO.DATE)
    private LocalDate createdAtGte;

    @DateTimeFormat(iso = DateTimeFormat.ISO.DATE)
    private LocalDate createdAtLt;

    /** 白名单校验，防 SQL 注入 */
    @Pattern(regexp = "^(createTime|id|amount)(,(asc|desc))?$")
    private String sort;

    private static final Map<String, String> SORT_WHITELIST = Map.of(
            "createTime", "create_time",
            "id", "id",
            "amount", "amount");

    public String toOrderBy() {
        if (!StringUtils.hasText(sort)) {
            return "id DESC";
        }
        String[] parts = sort.split(",");
        String column = SORT_WHITELIST.getOrDefault(parts[0], "id");
        String direction = parts.length > 1 && "asc".equalsIgnoreCase(parts[1]) ? "ASC" : "DESC";
        return column + " " + direction;
    }
}
```

**坑**：**排序字段必须白名单**，否则 `sort=id;DROP TABLE` → SQL 注入。

### 2.10 版本化

```java
// ① URL 版本（最常用）
GET /api/v1/orders

// ② Header 版本
GET /api/orders
Accept-Version: v1
API-Version: 1

// ③ Accept 头（content negotiation）
GET /api/orders
Accept: application/vnd.example.v1+json

// ④ 查询参数
GET /api/orders?version=1
```

| 方案 | 优点 | 缺点 |
|---|---|---|
| URL | 直观、易缓存、易调试、网关易路由 | URL 会变 |
| Header | URL 稳定 | 不好调试、缓存需 `Vary` |
| Accept | 最「REST」 | 复杂、调试困难 |
| 参数 | 简单 | 污染业务参数 |

**推荐：URL 版本**（`/api/v1/`），**大版本才升，小版本靠兼容**。

```java
@RestController
@RequestMapping("/api/v1/orders")
public class OrderControllerV1 { }

@RestController
@RequestMapping("/api/v2/orders")
public class OrderControllerV2 { }
```

**Spring 6.2+ 的 `@ApiVersion`**：

```java
@RestController
@RequestMapping("/api/orders")
public class OrderController {

    @GetMapping(version = "1.0")
    public Result<OrderVO> detailV1(@PathVariable Long id) { }

    @GetMapping(version = "2.0")
    public Result<OrderVOV2> detailV2(@PathVariable Long id) { }
}
```

**版本演进的兼容原则**：

```
① 新增字段 → 不升版本（客户端忽略未知字段）
② 新增接口 → 不升版本
③ 删除字段 → 升版本（或先标记 @Deprecated，观察 3 个月）
④ 改字段含义 → 升版本
⑤ 改 URL 结构 → 升版本
```

### 2.11 批量操作

```java
// ① 批量创建
POST /orders/batch
[{...}, {...}, {...}]

// ② 批量删除（用 body 传 ID 列表）
DELETE /orders
Content-Type: application/json
[1, 2, 3]

// ③ 批量更新（PATCH + 列表）
PATCH /orders/batch
[{ "id": 1, "status": "PAID" }, ...]
```

**坑**：**部分 HTTP 客户端/代理不支持 `DELETE` 带 body**。

**修复**：用 `POST /orders/batch-delete`（妥协），或 `DELETE /orders?ids=1,2,3`（有长度限制）。

```java
@Data
public class BatchResult<T> {
    private int successCount;
    private int failCount;
    private List<Failure> failures;

    @Data
    public static class Failure {
        private int index;
        private Object id;
        private String code;
        private String message;
    }
}
```

**关键**：**批量接口必须返回「部分成功」的信息**，不能一个失败全失败。

### 2.12 异步任务

```java
// ① 提交任务 → 202 + 任务 ID
@PostMapping("/orders/import")
public ResponseEntity<Result<String>> importOrders(@RequestPart MultipartFile file) {
    String taskId = importService.submit(file);
    return ResponseEntity.accepted()
            .header(HttpHeaders.LOCATION, "/api/v1/tasks/" + taskId)
            .body(Result.ok(taskId));
}

// ② 查询任务状态
@GetMapping("/tasks/{taskId}")
public Result<TaskVO> task(@PathVariable String taskId) {
    return Result.ok(taskService.get(taskId));
}
```

```json
{
  "taskId": "abc",
  "status": "RUNNING",
  "progress": 45,
  "total": 100,
  "result": null,
  "error": null
}
```

**状态码**：`POST` 提交 → `202 Accepted`；`GET` 查询 → `200`（不论任务成功与否，查询本身成功）。

### 2.13 文件上传与下载

```java
@PostMapping(value = "/files", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
public ResponseEntity<Result<FileVO>> upload(@RequestPart("file") MultipartFile file) {
    FileVO vo = fileService.upload(file);
    return ResponseEntity.created(URI.create("/api/v1/files/" + vo.getId()))
            .body(Result.ok(vo));
}
```

```java
@GetMapping("/files/{id}")
public ResponseEntity<Resource> download(@PathVariable Long id) {
    FileMeta meta = fileService.getMeta(id);
    Resource resource = fileService.load(id);

    return ResponseEntity.ok()
            .contentType(MediaType.parseMediaType(meta.getContentType()))
            .contentLength(meta.getSize())
            .header(HttpHeaders.CONTENT_DISPOSITION,
                    ContentDisposition.attachment()
                            .filename(meta.getName(), StandardCharsets.UTF_8)
                            .build()
                            .toString())
            .body(resource);
}
```

**坑**：**中文文件名乱码**。修复：`ContentDisposition.filename(name, UTF_8)`（RFC 5987 编码）。

**断点续传**：

```java
@GetMapping("/files/{id}")
public ResponseEntity<ResourceRegion> download(@PathVariable Long id,
        @RequestHeader(value = "Range", required = false) String range) {
    Resource resource = fileService.load(id);
    long contentLength = resource.contentLength();

    if (range == null) {
        return ResponseEntity.ok()
                .contentType(MediaType.APPLICATION_OCTET_STREAM)
                .body(new ResourceRegion(resource, 0, contentLength));
    }

    // Range: bytes=0-1023
    HttpRange r = HttpRange.parseRanges(range).get(0);
    long start = r.getRangeStart(contentLength);
    long end = r.getRangeEnd(contentLength);

    return ResponseEntity.status(HttpStatus.PARTIAL_CONTENT)
            .contentType(MediaType.APPLICATION_OCTET_STREAM)
            .header(HttpHeaders.CONTENT_RANGE, "bytes " + start + "-" + end + "/" + contentLength)
            .body(new ResourceRegion(resource, start, end - start + 1));
}
```

### 2.14 幂等设计

**幂等的 5 种方案**（详见第 14 章）：唯一索引 / 幂等 token / 状态机 / 乐观锁 / 分布式锁。

**REST 层面的幂等**：

```java
// 客户端传幂等键（推荐，Stripe 首创的业界标准）
POST /orders
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
```

```java
@PostMapping("/orders")
public ResponseEntity<Result<Long>> create(
        @RequestBody @Valid CreateOrderCmd cmd,
        @RequestHeader(value = "Idempotency-Key", required = false) String idemKey) {
    return ResponseEntity.ok(Result.ok(orderService.create(cmd, idemKey)));
}
```

---

## 3. 正确用法

### 3.1 完整的 Controller 示例

```java
@RestController
@RequestMapping("/api/v1/orders")
@RequiredArgsConstructor
@Validated
@Tag(name = "订单", description = "订单管理")
public class OrderController {

    private final OrderService orderService;

    /** 分页查询 */
    @GetMapping
    @Operation(summary = "分页查询订单")
    public Result<PageResult<OrderVO>> page(@Valid OrderQuery query) {
        return Result.ok(orderService.page(query));
    }

    /** 查询详情 */
    @GetMapping("/{id}")
    @Operation(summary = "查询订单详情")
    public ResponseEntity<Result<OrderVO>> detail(@PathVariable Long id) {
        return orderService.find(id)
                .map(vo -> ResponseEntity.ok(Result.ok(vo)))
                .orElseGet(() -> ResponseEntity.status(HttpStatus.NOT_FOUND)
                        .body(Result.fail(ErrorCode.ORDER_NOT_FOUND)));
    }

    /** 创建 */
    @PostMapping
    @Operation(summary = "创建订单")
    public ResponseEntity<Result<Long>> create(
            @RequestBody @Valid CreateOrderCmd cmd,
            @RequestHeader(value = "Idempotency-Key", required = false) String idemKey) {
        Long id = orderService.create(cmd, idemKey);
        return ResponseEntity.created(URI.create("/api/v1/orders/" + id))
                .body(Result.ok(id));
    }

    /** 全量更新 */
    @PutMapping("/{id}")
    @Operation(summary = "更新订单")
    public Result<OrderVO> update(@PathVariable Long id, @RequestBody @Valid UpdateOrderCmd cmd) {
        return Result.ok(orderService.update(id, cmd));
    }

    /** 部分更新（状态） */
    @PatchMapping("/{id}/status")
    @Operation(summary = "变更订单状态")
    public Result<OrderVO> changeStatus(@PathVariable Long id,
            @RequestBody @Valid ChangeStatusCmd cmd) {
        return Result.ok(orderService.changeStatus(id, cmd.getStatus()));
    }

    /** 删除 */
    @DeleteMapping("/{id}")
    @Operation(summary = "删除订单")
    public ResponseEntity<Void> delete(@PathVariable Long id) {
        boolean deleted = orderService.delete(id);
        return deleted ? ResponseEntity.noContent().build() : ResponseEntity.notFound().build();
    }

    /** 子资源 */
    @GetMapping("/{id}/items")
    @Operation(summary = "查询订单明细")
    public Result<List<OrderItemVO>> items(@PathVariable Long id) {
        return Result.ok(orderService.listItems(id));
    }

    /** 批量 */
    @PostMapping("/batch")
    @Operation(summary = "批量创建订单")
    public Result<BatchResult<Long>> batchCreate(
            @RequestBody @Valid @Size(max = 100) List<CreateOrderCmd> cmds) {
        return Result.ok(orderService.batchCreate(cmds));
    }

    /** 异步任务 */
    @PostMapping("/import")
    @Operation(summary = "导入订单（异步）")
    public ResponseEntity<Result<String>> importOrders(@RequestPart("file") MultipartFile file) {
        String taskId = orderService.submitImport(file);
        return ResponseEntity.accepted()
                .header(HttpHeaders.LOCATION, "/api/v1/tasks/" + taskId)
                .body(Result.ok(taskId));
    }
}
```

### 3.2 完整的 DTO 与校验

```java
@Data
public class CreateOrderCmd {
    @NotNull(message = "skuId 不能为空")
    private Long skuId;

    @NotNull @Min(value = 1, message = "数量至少为 1")
    @Max(value = 999, message = "数量最多 999")
    private Integer quantity;

    @NotBlank @Size(max = 32)
    private String receiver;

    @Pattern(regexp = "^1[3-9]\\d{9}$", message = "手机号格式错误")
    private String phone;

    @Valid @NotEmpty
    @Size(max = 50, message = "明细最多 50 条")
    private List<OrderItemCmd> items;

    @JsonFormat(pattern = "yyyy-MM-dd HH:mm:ss", timezone = "GMT+8")
    @Future(message = "期望时间必须是将来的时间")
    private LocalDateTime expectTime;
}
```

### 3.3 全局异常映射

```java
@RestControllerAdvice
@Slf4j
public class GlobalExceptionHandler {

    @ExceptionHandler(BizException.class)
    public ResponseEntity<Result<Void>> handleBiz(BizException e, HttpServletRequest req) {
        ErrorCode ec = e.getErrorCode();
        log.warn("biz error: code={} msg={} uri={}", ec.getCode(), e.getMessage(), req.getRequestURI());
        return ResponseEntity.status(ec.getHttpStatus())
                .body(Result.fail(ec.getCode(), e.getMessage()));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<Result<Void>> handleValid(MethodArgumentNotValidException e) {
        String msg = e.getBindingResult().getFieldErrors().stream()
                .map(fe -> fe.getField() + ": " + fe.getDefaultMessage())
                .collect(Collectors.joining("; "));
        return ResponseEntity.badRequest()
                .body(Result.fail(ErrorCode.PARAM_INVALID.getCode(), msg));
    }

    @ExceptionHandler(ConstraintViolationException.class)
    public ResponseEntity<Result<Void>> handleConstraint(ConstraintViolationException e) {
        String msg = e.getConstraintViolations().stream()
                .map(v -> v.getPropertyPath() + ": " + v.getMessage())
                .collect(Collectors.joining("; "));
        return ResponseEntity.badRequest()
                .body(Result.fail(ErrorCode.PARAM_INVALID.getCode(), msg));
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<Result<Void>> handleUnreadable(HttpMessageNotReadableException e) {
        return ResponseEntity.badRequest()
                .body(Result.fail(ErrorCode.PARAM_INVALID.getCode(), "请求体格式错误"));
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public ResponseEntity<Result<Void>> handleMethod(HttpRequestMethodNotSupportedException e) {
        return ResponseEntity.status(HttpStatus.METHOD_NOT_ALLOWED)
                .body(Result.fail(40500, "不支持的方法: " + e.getMethod()));
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    public ResponseEntity<Result<Void>> handleMediaType(HttpMediaTypeNotSupportedException e) {
        return ResponseEntity.status(HttpStatus.UNSUPPORTED_MEDIA_TYPE)
                .body(Result.fail(41500, "不支持的 Content-Type"));
    }

    @ExceptionHandler(NoHandlerFoundException.class)
    public ResponseEntity<Result<Void>> handle404(NoHandlerFoundException e) {
        return ResponseEntity.status(HttpStatus.NOT_FOUND)
                .body(Result.fail(40400, "接口不存在: " + e.getRequestURL()));
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<Result<Void>> handleAll(Exception e, HttpServletRequest req) {
        log.error("unexpected error: uri={}", req.getRequestURI(), e);
        return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                .body(Result.fail(ErrorCode.SYSTEM_ERROR));
    }
}
```

### 3.4 OpenAPI 文档

```java
@Configuration
public class OpenApiConfig {

    @Bean
    public OpenAPI openAPI() {
        return new OpenAPI()
                .info(new Info().title("订单服务 API").version("v1").description("订单相关接口"))
                .components(new Components()
                        .addSecuritySchemes("bearer", new SecurityScheme()
                                .type(SecurityScheme.Type.HTTP)
                                .scheme("bearer")
                                .bearerFormat("JWT")))
                .addSecurityItem(new SecurityRequirement().addList("bearer"));
    }
}
```

```yaml
springdoc:
  api-docs:
    path: /v3/api-docs
  swagger-ui:
    path: /swagger-ui.html
    tags-sorter: alpha
    operations-sorter: method
  default-produces-media-type: application/json

# 生产必须关闭
# springdoc:
#   api-docs:
#     enabled: false
#   swagger-ui:
#     enabled: false
```

### 3.5 接口规范清单（团队落地）

```markdown
# 接口规范 v1.0

## 1. URL
- 前缀：/api/v{version}/
- 资源：复数名词、kebab-case
- 层级：不超过 2 层
- 无尾斜杠

## 2. 方法
- GET 查询、POST 创建、PUT 全量更新、PATCH 部分更新、DELETE 删除
- 查询禁止用 POST

## 3. 状态码
- 200 成功、201 创建、204 删除、400 参数错、401 未登录、403 无权限
- 404 不存在、409 冲突、429 限流、500 系统错误

## 4. 响应体
{ "code": 0, "message": "success", "data": {}, "traceId": "xxx" }

## 5. 错误码
- 0 成功 / 1xxxx 通用 / 2xxxx 用户 / 3xxxx 订单 / 9xxxx 系统

## 6. 分页
- 请求：page（从 1 开始）、size（默认 20，最大 100）
- 响应：{ records, total, page, size, pages }

## 7. 排序
- sort=field,asc|desc；字段白名单

## 8. 日期
- 传输：yyyy-MM-dd HH:mm:ss（GMT+8）
- 类型：LocalDateTime / LocalDate

## 9. 幂等
- 创建类接口支持 Idempotency-Key

## 10. 文档
- OpenAPI 3.0；生产关闭
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Spring 4.3 | `@GetMapping` / `@PostMapping` 等组合注解 |
| Spring 5.0 | `HiddenHttpMethodFilter` 支持 `PATCH` |
| Spring 5.3 | `PathPatternParser` 默认（性能更好，尾斜杠不匹配） |
| Spring 6.0 | `ProblemDetail`（RFC 7807）；`@HttpExchange` |
| Spring 6.1 | `RestClient`（替代 `RestTemplate`） |
| Spring 6.2 | `@ApiVersion`（内置版本化） |

**`ProblemDetail`（RFC 7807）**：

```java
@ExceptionHandler(BizException.class)
public ProblemDetail handleBiz(BizException e) {
    ProblemDetail pd = ProblemDetail.forStatusAndDetail(
            HttpStatus.valueOf(e.getErrorCode().getHttpStatus()), e.getMessage());
    pd.setTitle(e.getErrorCode().name());
    pd.setProperty("code", e.getErrorCode().getCode());
    pd.setProperty("timestamp", Instant.now());
    return pd;
}
```

```json
{
  "type": "about:blank",
  "title": "ORDER_NOT_FOUND",
  "status": 404,
  "detail": "订单不存在",
  "instance": "/api/v1/orders/1",
  "code": 30001,
  "timestamp": "2024-01-01T10:00:00Z"
}
```

---

## 5. 对比与选型

### 5.1 REST vs RPC

| | REST | RPC（gRPC / Dubbo） |
|---|---|---|
| 协议 | HTTP/1.1 或 HTTP/2 | HTTP/2（gRPC）/ 自定义（Dubbo） |
| 数据格式 | JSON（文本） | Protobuf（二进制）/ Hessian |
| 性能 | 一般 | 高（序列化小、连接复用） |
| 可读性 | ✅ 好 | ❌ 需工具 |
| 浏览器支持 | ✅ 原生 | ❌ 需 grpc-web |
| 缓存 | ✅ HTTP 缓存 | ❌ 需自建 |
| 适用 | **对外 API、前后端** | **内部服务间** |

**结论**：**对外 REST，对内 RPC**。

### 5.2 `PUT` vs `POST` 做更新

| | `PUT` | `POST` |
|---|---|---|
| 语义 | 替换资源 | 创建 / 非幂等操作 |
| 幂等 | ✅ | ❌ |
| 重试 | ✅ 安全 | ❌ 可能重复 |
| 推荐 | **全量更新** | **创建、复杂操作** |

### 5.3 统一响应体 vs 直接返回

| | 统一 `Result<T>` | 直接返回 `T` |
|---|---|---|
| 前端处理 | 统一拦截 | 需判断状态码 |
| 业务码 | ✅ | ❌（只能靠 HTTP 码） |
| 侵入性 | 高（所有接口包一层） | 低 |
| 推荐 | **国内主流** | **对外公开 API / 内部 RPC** |

### 5.4 分页方案对比

| | offset 分页 | 游标分页 | 键集分页 |
|---|---|---|---|
| 跳页 | ✅ | ❌ | ❌ |
| 深分页性能 | ❌ 慢 | ✅ 快 | ✅ 快 |
| 数据一致性 | ❌ 会重复/漏 | ✅ | ✅ |
| 实现复杂度 | 低 | 中 | 中 |
| 适用 | 后台管理 | 信息流 | 大数据量导出 |

---

## 6. 常见坑

### 6.1 坑一：URL 里有动词

```java
@PostMapping("/orders/create")   // ❌
@PostMapping("/orders")          // ✅
```

### 6.2 坑二：查询用 POST

```java
@PostMapping("/orders/query")    // ❌ 无法缓存、无法分享链接、语义错
@GetMapping("/orders")           // ✅
```

### 6.3 坑三：状态码全 200

```java
@GetMapping("/{id}")
public Result<OrderVO> detail(@PathVariable Long id) {
    OrderVO vo = orderService.get(id);
    if (vo == null) {
        return Result.fail(40400, "订单不存在");   // ❌ HTTP 仍是 200
    }
    return Result.ok(vo);
}
```

**后果**：**监控看不出错误率、网关无法分流、CDN 缓存错误响应**。修复：用 `ResponseEntity` 设置状态码。

### 6.4 坑四：`401` 和 `403` 混用

```java
if (token == null) {
    return Result.fail(403, "未登录");    // ❌ 应该是 401
}
if (!hasPermission) {
    return Result.fail(401, "无权限");    // ❌ 应该是 403
}
```

### 6.5 坑五：`201` 没带 `Location`

```java
@PostMapping
public Result<Long> create(@RequestBody CreateOrderCmd cmd) {
    return Result.ok(orderService.create(cmd));   // ❌ 201 应带 Location
}
```

```java
@PostMapping
public ResponseEntity<Result<Long>> create(@RequestBody CreateOrderCmd cmd) {
    Long id = orderService.create(cmd);
    return ResponseEntity.created(URI.create("/api/v1/orders/" + id)).body(Result.ok(id));
}
```

### 6.6 坑六：`DELETE` 返回 `200` + body

```java
@DeleteMapping("/{id}")
public Result<Void> delete(@PathVariable Long id) {
    orderService.delete(id);
    return Result.ok(null);   // ❌ 应 204
}
```

修复：`ResponseEntity.noContent().build()`。

### 6.7 坑七：分页 `size` 无上限

```java
@GetMapping("/orders")
public Result<?> list(@RequestParam(defaultValue = "20") int size) { }   // ❌ size=1000000
```

修复：`@Min(1) @Max(100) private int size = 20;`

### 6.8 坑八：排序字段未白名单 → SQL 注入

```java
String orderBy = query.getSort();   // ❌ 直接拼进 SQL
```

修复：白名单映射（见 2.9）。

### 6.9 坑九：URL 用驼峰

```
❌ /api/v1/orderItems
✅ /api/v1/order-items
```

**原因**：部分代理会把 URL 转小写。

### 6.10 坑十：URL 尾斜杠导致 404

```
❌ /api/v1/orders/
✅ /api/v1/orders
```

**Spring 6 已移除 `setUseTrailingSlashMatch`**，`/orders/` 和 `/orders` 不等价。

### 6.11 坑十一：版本号放在资源后面

```
❌ /api/orders/v1
✅ /api/v1/orders
```

**原因**：版本是「API 的版本」，不是「资源的子路径」。

### 6.12 坑十二：`PATCH` 无法区分 null 和未传

见 2.4。用 `Optional` 或 JSON Merge Patch。

### 6.13 坑十三：批量接口一个失败全失败

```java
@PostMapping("/batch")
public Result<Void> batch(@RequestBody List<CreateOrderCmd> cmds) {
    for (CreateOrderCmd cmd : cmds) {
        orderService.create(cmd);   // ❌ 一个抛异常，前面白做
    }
    return Result.ok(null);
}
```

修复：**返回 `BatchResult`，逐条记录成功/失败**。

### 6.14 坑十四：文件下载中文名乱码

```java
response.setHeader("Content-Disposition", "attachment; filename=" + fileName);   // ❌ 中文乱码
```

修复：`ContentDisposition.attachment().filename(fileName, StandardCharsets.UTF_8).build().toString()`。

### 6.15 坑十五：Swagger 在生产暴露

**风险**：**泄露全部接口、参数、内部错误码**。修复：生产关闭 + 权限控制。

### 6.16 坑十六：错误响应泄露堆栈

```json
{ "code": 500, "message": "java.sql.SQLException: Table 'order' doesn't exist\n\tat com.mysql..." }
```

**风险**：**泄露表名、类名、框架版本**。修复：**生产只返回通用消息 + `traceId`**，详细堆栈写日志。

### 6.17 坑十七：`traceId` 没返回

**问题**：**用户报障时无法定位日志**。修复：**所有响应（含错误）都带 `traceId`**。

```java
@RestControllerAdvice
public class TraceIdAdvice implements ResponseBodyAdvice<Object> {
    @Override
    public Object beforeBodyWrite(Object body, ...) {
        if (body instanceof Result<?> r) {
            r.setTraceId(MDC.get("traceId"));
        }
        return body;
    }
}
```

### 6.18 坑十八：`Content-Type` 未声明

```java
@PostMapping(value = "/orders", consumes = MediaType.APPLICATION_JSON_VALUE)
```

**不声明** → 前端传 `text/plain` 也能进（Jackson 可能解析失败）。修复：**显式声明 `consumes` / `produces`**。

---

## 7. 自测

### 概念问

1. REST 的 Richardson 成熟度模型的 4 个 Level 分别是什么？工程上做到哪一级？
2. `PUT` 和 `PATCH` 的本质区别？为什么 `PATCH` 理论上不幂等？
3. `401` 和 `403` 的区别？`400` 和 `422` 的区别？

### 对比问

4. 统一响应体「流派 A（HTTP 码有意义）」和「流派 B（永远 200）」的取舍？
5. URL 版本、Header 版本、Accept 版本各自的优缺点？
6. offset 分页、游标分页、键集分页的适用场景？

### 场景问

7. 「订单状态机流转接口」怎么设计 URL 和方法？
8. 「批量导入 10 万条订单」怎么设计接口？
9. 「前端说接口报错但监控显示错误率 0%」——可能原因？

### 参考答案要点

1. Level 0：一个 URL 一个方法（SOAP）；Level 1：资源（多 URL，仍用 POST）；Level 2：HTTP 方法 + 状态码；Level 3：HATEOAS（超媒体）。工程上做到 **Level 2** 即可，Level 3 收益低、成本高。
2. `PUT` 是**全量替换**（未传字段置 null/默认值），`PATCH` 是**部分更新**（未传字段保持不变）。`PATCH` 理论上不幂等，因为如果请求体是「相对操作」（如 `{"op":"increment","value":1}`），重复执行结果不同；若实现为「绝对赋值」则可幂等，但规范不保证。
3. `401` = 未认证（不知道你是谁，需登录，带 `WWW-Authenticate`）；`403` = 已认证但无权限（知道你是谁，但不能做）。`400` = 请求本身有问题（语法/类型/必填）；`422` = 格式正确但业务语义不通过。国内实践多用 `400` + 业务码。
4. 流派 A 对网关、监控、CDN、重试策略友好，是主流方向；流派 B 前端处理简单、历史包袱少，但监控失真、错误响应会被缓存、网关无法按状态码分流。**新项目推荐 A + 业务码**。
5. URL：直观、易调试、易缓存、网关易路由，但 URL 会变；Header：URL 稳定，但调试麻烦、缓存需 `Vary`；Accept：最符合 content negotiation，但复杂、工具支持差。**推荐 URL 版本**。
6. offset：可跳页，后台管理；深分页慢、数据变动会重复/漏。游标：O(1)、一致性，信息流；不能跳页。键集：用索引列做条件，大数据量导出。
7. `PATCH /api/v1/orders/{id}/status`，body `{"status":"PAID"}`；或用子资源动作 `POST /api/v1/orders/{id}/cancel`（当动作不是简单字段赋值时，用「动作子资源」更清晰）。
8. `POST /api/v1/orders/import` 上传文件 → `202 Accepted` + `Location: /api/v1/tasks/{taskId}`；前端轮询 `GET /api/v1/tasks/{taskId}` 拿进度；完成后从 `result` 里取成功/失败明细。
9. ① 状态码全是 200（错误码在 body 里）；② 监控只统计 5xx；③ 异常被 `catch` 后返回 `Result.fail`；④ 网关把 4xx 也当成功；⑤ 前端把网络错误当业务错误。修复：**HTTP 状态码与业务码同时正确**。

---

## 8. 延伸阅读

- 上一章：Spring Boot 自动配置与启动流程
- 下一章：参数校验与统一响应
- 本卷第 1 章：HTTP 协议（方法、状态码、缓存）
- 本卷第 7 章：参数绑定与返回值处理
- 本卷第 14 章：接口幂等与限流
- RFC 7231（HTTP 语义）、RFC 7807（Problem Details）、RFC 5988（Link header）

---

**下一章** → [第 12 章 · 参数校验与统一响应](12-参数校验与统一响应.md)