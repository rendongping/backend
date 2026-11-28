# 附录 A · 版本迁移对照表

> **一句话结论**：**照旧教程敲代码报错，90% 是这四件事**：① `javax` 改 `jakarta`；② `spring.factories` 改 `AutoConfiguration.imports`；③ JDK 8 的 API 被移除或改签名；④ 配置项前缀改名（`spring.redis` → `spring.data.redis`）。
> **用法**：**遇到编译错误 / 启动报错 / 配置不生效，先在本附录搜关键词**，再回正文看原理。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 你项目的 JDK 版本、Spring Boot 版本、Tomcat 版本分别是什么 | `mvn dependency:tree` / `java -version` |
| 2. `javax.servlet` 和 `jakarta.servlet` 是同一个包吗 | 本附录 §3 |
| 3. 自动配置类从哪个文件加载 | 第 9 卷第 10 章 |
| 4. `spring.factories` 现在还能用吗 | 本附录 §4 |
| 5. 你的旧项目要升 Boot 3，第一步做什么 | 本附录 §3.4 |

---

## 1. 版本对应关系总表

### 1.1 一张表看清「谁配谁」

| Spring Boot | Spring Framework | JDK 要求 | Tomcat | Servlet | Jakarta EE | 备注 |
|---|---|---|---|---|---|---|
| 1.5 | 4.3 | 7+ | 8.5 | 3.1（`javax`） | — | 已停止维护 |
| 2.0 | 5.0 | 8+ | 8.5 | 3.1（`javax`） | — | 响应式入门 |
| 2.3 | 5.2 | 8+ | 9.0 | 4.0（`javax`） | — | 国内存量最多 |
| 2.6 | 5.3 | 8+ | 9.0 | 4.0（`javax`） | — | `spring.factories` 最后的黄金期 |
| **2.7** | **5.3** | **8+** | **9.0** | **4.0（`javax`）** | — | **引入 `AutoConfiguration.imports`** |
| **3.0** | **6.0** | **17+** | **10.0** | **5.0（`jakarta`）** | **9/10** | **`javax` → `jakarta` 大迁移** |
| 3.1 | 6.0 | 17+ | 10.0 | 5.0（`jakarta`） | 9/10 | 虚拟线程预览 |
| 3.2 | 6.1 | 17+ | 10.1 | 6.0（`jakarta`） | 10 | 虚拟线程正式（配 JDK 21） |
| 3.3 | 6.1 | 17+ | 10.1 | 6.0（`jakarta`） | 10 | — |
| 3.4 | 6.1 | 17+ | 10.1 | 6.0（`jakarta`） | 10 | — |

**⚠️ 最常见的报错**：`Spring Boot 3.x + JDK 8` → 启动直接 `Unsupported class file major version 52`。**Boot 3 强制 JDK 17+**。

### 1.2 版本不匹配的典型症状

| 症状 | 原因 | 处理 |
|---|---|---|
| `NoSuchMethodError` / `NoClassDefFoundError` | Spring Cloud 与 Boot 版本不对应 | 查 Spring Cloud 官方「版本对应表」 |
| `Unsupported class file major version 52` | Boot 3 用了 JDK 8 | 换 JDK 17+ |
| `ClassNotFoundException: jakarta.servlet.Filter` | 依赖还是 `javax` 版 | 换 `jakarta` 版依赖 |
| 启动后接口 404，无任何报错 | 组件扫描路径不对 / `@Configuration` 没被加载 | 看 `--debug` 的 `CONDITIONS EVALUATION REPORT` |
| `spring.factories` 里的自动配置不生效 | Boot 2.7+ 改读 `AutoConfiguration.imports` | 见 §4 |

---

## 2. JDK 8 → 21 语言与 API 差异

### 2.1 语言特性演进

| 版本 | 特性 | 是否影响旧代码 |
|---|---|---|
| **8** | Lambda、方法引用、`Stream`、`Optional`、接口 `default` / `static` 方法、`CompletableFuture`、新日期时间 API | 基线 |
| **9** | 模块化（JPMS）、`List.of()` 等工厂方法、`var` 局部变量（**10**）、`try-with-resources` 改进 | 工厂方法返回**不可变**集合，是高频坑 |
| **10** | `var` 局部变量类型推断 | 不影响 |
| **11** | `String.isBlank/strip/repeat/lines`、`Files.readString/writeString`、`HttpClient` 标准化、**移除 Java EE 模块**、**移除 Nashorn** | **`javax.xml.bind` 等消失** |
| **12~15** | `switch` 表达式（14 正式）、文本块（15 正式）、`instanceof` 模式匹配（16 正式）、`record`（16 正式） | 不影响 |
| **16** | **`--illegal-access=deny` 成为默认**（反射访问 JDK 内部类报错） | **强反射框架可能炸** |
| **17** | 密封类（`sealed`）、`RandomGenerator`、**移除 Security Manager（弃用）** | LTS 基线 |
| **21** | **虚拟线程**、**模式匹配 for switch**、`SequencedCollection`、`record` 模式、分代 ZGC | LTS 新基线 |

### 2.2 高频 API 变更（会直接编译失败）

| 场景 | JDK 8 写法 | JDK 21 写法 |
|---|---|---|
| 集合工厂 | `Arrays.asList(1,2,3)` | `List.of(1,2,3)`（**不可变**） |
| 集合工厂（Map） | `new HashMap<>() {{ put(...); }}` | `Map.of("a",1,"b",2)`（**不可变，且最多 10 对**） |
| 字符串判空 | `s.trim().isEmpty()` | `s.isBlank()` |
| 字符串去空白 | `s.trim()` | `s.strip()`（**Unicode 感知**） |
| 读文件 | `new String(Files.readAllBytes(p), UTF_8)` | `Files.readString(p)` |
| 写文件 | `Files.write(p, s.getBytes(UTF_8))` | `Files.writeString(p, s)` |
| HTTP 客户端 | `HttpURLConnection` / Apache HttpClient | `java.net.http.HttpClient` |
| 日期格式化 | `new SimpleDateFormat("yyyy-MM-dd")`（**非线程安全**） | `DateTimeFormatter.ofPattern("yyyy-MM-dd")`（**线程安全**） |
| 日期取值 | `Calendar.get(Calendar.MONTH)`（**0 基**） | `LocalDate.getMonthValue()`（**1 基**） |
| 可空返回 | 返回 `null` | `Optional<T>` |
| 数字溢出检查 | 手工判断 | `Math.addExact(a, b)` |

### 2.3 JDK 11 / 17 移除的模块与类（编译或运行期炸）

| 移除项 | 所属 | 替代 |
|---|---|---|
| `javax.xml.bind.*`（JAXB） | Java EE | 加 `jakarta.xml.bind-api` + `jaxb-runtime` |
| `javax.annotation.*`（`@PostConstruct` 等） | Java EE | `jakarta.annotation-api` |
| `javax.activation.*` | Java EE | `jakarta.activation-api` |
| `javax.jws.*` / `javax.xml.ws.*`（JAX-WS） | Java EE | 换 CXF / 独立依赖 |
| `javax.transaction.*`（JTA） | Java EE | `jakarta.transaction-api` |
| `sun.misc.Unsafe` 的多数方法 | JDK 内部 | `VarHandle` / `MethodHandles` |
| `Nashorn`（`jdk.nashorn.*`） | JDK 15 移除 | GraalJS |
| `SecurityManager` | JDK 17 弃用、21 仍可但不建议 | 无（改用容器/OS 层隔离） |
| `finalize()` | JDK 18 弃用 | `Cleaner` / `try-with-resources` |
| `Thread.stop/suspend/resume` | 早已弃用、JDK 20 移除 | 中断 + 标志位 |

### 2.4 JDK 16+ 的「强封装」坑

```java
// JDK 8：能跑
Field f = String.class.getDeclaredField("value");
f.setAccessible(true);   // 拿到 char[]

// JDK 16+：抛 InaccessibleObjectException
// java.lang.reflect.InaccessibleObjectException:
//   Unable to make field private final byte[] java.lang.String.value accessible
```

**原因**：JDK 16 起 `--illegal-access=deny` 成为默认，`java.base` 等模块不再对「深度反射」开放。

**三个解法**（按推荐度）：

```bash
# ① 推荐：升级框架（Spring 6 / Hibernate 6 / Jackson 2.15+ 都已适配）
# ② 过渡：显式开放（要写全包名，且逐个模块加）
--add-opens java.base/java.lang=ALL-UNNAMED
--add-opens java.base/java.util=ALL-UNNAMED
--add-opens java.base/java.math=ALL-UNNAMED
# ③ 兜底（不推荐，等于关掉保护）
--illegal-access=permit   # JDK 17 起已完全无效，只能靠 --add-opens
```

**常见需要 `--add-opens` 的包**：

| 包 | 谁需要 |
|---|---|
| `java.base/java.lang` | 反射改 `String`、`Integer` 缓存、`Thread` 内部字段 |
| `java.base/java.util` | 反射改 `ArrayList` 内部数组、`HashMap` 表 |
| `java.base/java.math` | `BigDecimal` 内部（Jackson 序列化偶发） |
| `java.base/java.time` | `LocalDateTime` 内部（老版 Jackson） |
| `java.base/java.io` | 老版序列化框架 |
| `java.base/sun.nio.ch` | Netty 4.0.x（**Netty 4.1.68+ 已修**） |

### 2.5 GC 与运行时默认值变化

| 项 | JDK 8 | JDK 11 | JDK 17 | JDK 21 |
|---|---|---|---|---|
| 默认 GC | Parallel | G1 | G1 | G1 |
| 默认堆上限 | 物理内存 1/4 | 同 | 同 | 同 |
| `-XX:+UseStringDeduplication` | 需手开 | G1 可开 | 同 | 同 |
| 容器感知（Cgroup） | **8u191+ 才感知** | 完整 | 完整 | 完整 |
| `MaxRAMPercentage` 默认 | 25 | 25 | 25 | 25 |
| ZGC | 无 | 实验（11） | 生产可用（15+） | **分代 ZGC** |
| 虚拟线程 | 无 | 无 | 无 | **正式** |

**⚠️ 容器里最常踩的坑**：JDK 8u131~8u190 的 JVM **不感知 cgroup 内存限制**，容器限 2G 但 JVM 按宿主机 64G 算堆（16G）→ **`OOMKilled`**。详见第 10 卷第 9 章。

---

## 3. `javax` → `jakarta` 迁移（Boot 2 → Boot 3 最大的一块）

### 3.1 为什么改名

`Oracle` 把 Java EE 捐给 `Eclipse` 基金会，但**「Java」商标不能转让**，所以规范包名必须从 `javax.*` 改成 `jakarta.*`。

**注意**：**不是所有 `javax.*` 都改**。只有「Java EE 规范」的那部分改，JDK 自带的 `javax` 包**不动**。

### 3.2 改与不改的完整清单

| 包 | 改不改 | 说明 |
|---|---|---|
| `javax.servlet.*` | **改** → `jakarta.servlet.*` | Servlet 规范 |
| `javax.servlet.http.*` | **改** → `jakarta.servlet.http.*` | — |
| `javax.persistence.*` | **改** → `jakarta.persistence.*` | JPA |
| `javax.validation.*` | **改** → `jakarta.validation.*` | Bean Validation |
| `javax.annotation.*` | **改** → `jakarta.annotation.*` | `@PostConstruct` / `@PreDestroy` / `@Resource` |
| `javax.transaction.*` | **改** → `jakarta.transaction.*` | JTA |
| `javax.ws.rs.*` | **改** → `jakarta.ws.rs.*` | JAX-RS |
| `javax.websocket.*` | **改** → `jakarta.websocket.*` | — |
| `javax.mail.*` | **改** → `jakarta.mail.*` | — |
| `javax.el.*` | **改** → `jakarta.el.*` | — |
| `javax.crypto.*` | **不改** | JDK 自带（加密） |
| `javax.net.*` | **不改** | JDK 自带（网络） |
| `javax.naming.*` | **不改** | JDK 自带（JNDI） |
| `javax.sql.*` | **不改** | JDK 自带（`DataSource`） |
| `javax.xml.parsers.*` | **不改** | JDK 自带（XML） |
| `javax.management.*` | **不改** | JDK 自带（JMX） |
| `javax.swing.*` | **不改** | JDK 自带（GUI） |
| `javax.imageio.*` | **不改** | JDK 自带 |

**判断口诀**：**「JDK 自带的 `javax` 不动，Java EE 的 `javax` 全改 `jakarta`」**。`javax.crypto` / `javax.net` / `javax.sql` / `javax.xml` / `javax.naming` / `javax.management` / `javax.swing` / `javax.imageio` 都属于 JDK 自带。

### 3.3 依赖坐标对照

| 用途 | Boot 2（`javax`） | Boot 3（`jakarta`） |
|---|---|---|
| Servlet API | `javax.servlet:javax.servlet-api` | `jakarta.servlet:jakarta.servlet-api` |
| JPA | `javax.persistence:javax.persistence-api` | `jakarta.persistence:jakarta.persistence-api` |
| 校验 | `javax.validation:validation-api` | `jakarta.validation:jakarta.validation-api` |
| 注解 | `javax.annotation:javax.annotation-api` | `jakarta.annotation:jakarta.annotation-api` |
| JAXB | `javax.xml.bind:jaxb-api` | `jakarta.xml.bind:jakarta.xml.bind-api` |
| JTA | `javax.transaction:javax.transaction-api` | `jakarta.transaction:jakarta.transaction-api` |
| MyBatis-Plus | `mybatis-plus-boot-starter` | **`mybatis-plus-spring-boot3-starter`** |
| Swagger | `springfox-boot-starter`（**Boot 3 完全不支持**） | **`springdoc-openapi-starter-webmvc-ui`** |
| 参数校验 | `hibernate-validator` 6.x | `hibernate-validator` **8.x** |
| Redis 客户端 | `spring-boot-starter-data-redis` | 同名（内部已换） |

**⚠️ 三个最坑的依赖**：

1. **`springfox` 在 Boot 3 下必然失败**（它内部硬编码 `javax.servlet`，且已停止维护）→ 换 **`springdoc-openapi`**。
2. **`mybatis-plus` 必须换 `spring-boot3-starter`**，否则 `NoClassDefFoundError: javax/servlet/...`。
3. **`spring-boot-starter-validation`** 在 Boot 2.3 后**不再随 web starter 传递**，必须显式引入。

### 3.4 迁移步骤（可照做）

```bash
# ① 先升 JDK（Boot 3 要求 17+），确认项目能在 JDK 17 编译
# ② 用 OpenRewrite 自动改包名（官方推荐）
mvn -U org.openrewrite.maven:rewrite-maven-plugin:run \
  -Drewrite.recipeArtifactCoordinates=org.openrewrite.recipe:rewrite-spring:RELEASE \
  -Drewrite.activeRecipes=org.openrewrite.java.spring.boot3.UpgradeSpringBoot_3_0

# ③ 手工检查（自动改不全的三处）
#    a. 自定义 Filter / Servlet / Listener 的 import
#    b. XML 配置文件里的 <filter-class> 全限定名
#    c. web.xml 的 version 与 schemaLocation（Boot 项目一般没有）
```

**逐项检查清单**：

- [ ] `pom.xml` 的 `spring-boot-starter-parent` 版本改成 `3.x`
- [ ] JDK 改成 17+（`maven.compiler.release=17`）
- [ ] 全局搜 `javax.servlet` / `javax.persistence` / `javax.validation` / `javax.annotation`，逐个替换
- [ ] `springfox` → `springdoc-openapi`
- [ ] `mybatis-plus-boot-starter` → `mybatis-plus-spring-boot3-starter`
- [ ] `hibernate-validator` 升 8.x
- [ ] `@Autowired` 字段注入改构造器注入（Boot 3 对循环依赖默认报错，见 §5.3）
- [ ] 配置项前缀改名（见 §5.1）
- [ ] `spring.factories` 的自动配置改 `AutoConfiguration.imports`（见 §4）
- [ ] 自定义 `WebMvcConfigurer` / `HandlerInterceptor` 的 import 改 `jakarta`
- [ ] 跑一遍 `mvn dependency:tree`，确认没有残留的 `javax.*` 传递依赖

---

## 4. `spring.factories` → `AutoConfiguration.imports`

### 4.1 差异

| 项 | Boot ≤ 2.6 | Boot 2.7+ / 3.x |
|---|---|---|
| 文件路径 | `META-INF/spring.factories` | `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports` |
| 格式 | `key=value1,value2`（properties） | **一行一个类名**（纯文本） |
| 用途 | **所有 SPI 扩展点共用**（自动配置、`EnvironmentPostProcessor`、`FailureAnalyzer`…） | **只装自动配置** |
| 加载性能 | 慢（一个文件装所有，要全解析） | 快（专用文件，直读） |
| 3.x 状态 | **`EnableAutoConfiguration` 键已移除**（其他键仍可用） | 唯一方式 |

### 4.2 迁移写法

**旧（Boot ≤ 2.6）**：

```properties
# META-INF/spring.factories
org.springframework.boot.autoconfigure.EnableAutoConfiguration=\
com.example.MyAutoConfiguration,\
com.example.OtherAutoConfiguration
```

**新（Boot 2.7+ / 3.x）**：

```
# META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports
com.example.MyAutoConfiguration
com.example.OtherAutoConfiguration
```

**注意**：**不是 `spring.factories` 整个废弃了**。`EnvironmentPostProcessor` / `ApplicationContextInitializer` / `FailureAnalyzer` 这些扩展点**仍然用 `spring.factories`**。只有「自动配置」这一项搬家了。

### 4.3 自动配置类本身的写法变化

```java
// Boot 2.x
@Configuration
@ConditionalOnClass(MyService.class)
public class MyAutoConfiguration { }

// Boot 3.x（推荐）
@AutoConfiguration                          // 新增：语义更明确，且自动处理顺序
@ConditionalOnClass(MyService.class)
public class MyAutoConfiguration { }
```

`@AutoConfiguration` 的两个好处：① 明确「这是自动配置类」，不会被组件扫描误扫；② 支持 `before` / `after` 属性声明顺序。

---

## 5. 配置项前缀变更（最容易「静默失效」）

### 5.1 高频改名表

| 功能 | Boot 2.x | Boot 3.x |
|---|---|---|
| Redis | **`spring.redis.*`** | **`spring.data.redis.*`** |
| Cassandra | `spring.data.cassandra.*` | 同 |
| MongoDB | `spring.data.mongodb.*` | 同 |
| Elasticsearch | `spring.elasticsearch.*` | 同（客户端换了） |
| 数据源初始化 | `spring.datasource.initialization-mode` | **`spring.sql.init.mode`** |
| 数据源 schema | `spring.datasource.schema` | **`spring.sql.init.schema-locations`** |
| 数据源 data | `spring.datasource.data` | **`spring.sql.init.data-locations`** |
| JPA 方言 | `spring.jpa.database-platform` | 同（但方言类名可能变） |
| 静态资源 | `spring.resources.*` | **`spring.web.resources.*`** |
| 路径匹配 | `spring.mvc.pathmatch.matching-strategy=ant_path_matcher` | **默认 `path_pattern_parser`**（Ant 风格 `**` 行为有变） |
| 文件上传 | `spring.servlet.multipart.*` | 同 |
| 链路追踪 | `spring.sleuth.*` | **`management.tracing.*`**（Sleuth 已并入 Micrometer Tracing） |
| 健康检查 | `management.endpoint.health.show-details` | 同 |
| 指标 | `management.metrics.*` | **`management.observations.*`** / `management.metrics.*` 部分保留 |

**⚠️ 最坑的**：`spring.redis.*` 在 Boot 3 下**不报错、不生效**，Redis 连到 `localhost:6379` 默认值。**升级后一定全局搜 `spring.redis`**。

### 5.2 `path_pattern_parser` 的行为变化

```java
// Boot 2（AntPathMatcher）
@GetMapping("/api/**/detail")   // 能匹配 /api/a/b/detail

// Boot 3（PathPatternParser，默认）
@GetMapping("/api/**/detail")   // ⚠️ 报错：'**' 只能出现在末尾
```

**修复**：① 改回 `spring.mvc.pathmatch.matching-strategy=ant_path_matcher`（过渡）；② 或改路径设计，`**` 只放末尾。

### 5.3 循环依赖从「能跑」变「报错」

```java
// Boot 2.6+ 默认禁止循环依赖，报：
// The dependencies of some of the beans in the application context form a cycle

// 过渡方案（不推荐，只是让老代码先跑起来）
spring.main.allow-circular-references=true
```

**正确做法**：改成构造器注入 + 重构依赖方向，或用 `@Lazy` 打断。详见第 9 卷第 4 章。

---

## 6. 其他常见迁移点

### 6.1 日志

| 项 | Boot 2.x | Boot 3.x |
|---|---|---|
| 默认实现 | Logback 1.2 | **Logback 1.4** |
| `logback.xml` 的 `<configuration debug>` | 可用 | 可用 |
| `LoggingSystem` SPI | `spring.factories` | 同 |
| 结构化日志 | 无 | **`logging.structured.format.console=ecs`**（3.4+） |

### 6.2 监控

| 项 | Boot 2.x | Boot 3.x |
|---|---|---|
| 追踪 | Spring Cloud Sleuth | **Micrometer Tracing**（`io.micrometer:tracing-bridge-brave` 或 `-otel`） |
| 指标门面 | Micrometer 1.9 | Micrometer 1.12+ |
| Prometheus | `micrometer-registry-prometheus` | 同 |
| Actuator 端点 | `/actuator/health` 等 | 同，但部分端点默认不暴露 |

### 6.3 测试

| 项 | Boot 2.x | Boot 3.x |
|---|---|---|
| `@MockBean` | 可用 | **3.4 起弃用** → `@MockitoBean` |
| `@SpyBean` | 可用 | **3.4 起弃用** → `@MockitoSpyBean` |
| JUnit | 5.8 | 5.10+ |
| Testcontainers | 1.17 | 1.19+ |

### 6.4 Tomcat 10 的额外变化

| 项 | Tomcat 9 | Tomcat 10 |
|---|---|---|
| 包名 | `javax.servlet` | `jakarta.servlet` |
| `web.xml` 版本 | 4.0 | **5.0 / 6.0** |
| `Cookie` 的 `SameSite` | 需手写 | **原生支持** |
| `HttpServletRequest.getParts()` | 同 | 同 |
| 默认 `URIEncoding` | UTF-8 | UTF-8 |

---

## 7. 迁移自测（10 题）

| # | 问题 | 答案要点 |
|---|---|---|
| 1 | `javax.crypto` 要不要改 `jakarta.crypto` | **不改**，JDK 自带 |
| 2 | `javax.validation` 要不要改 | **要改**，Bean Validation 是 Java EE 规范 |
| 3 | Boot 3 最低 JDK 版本 | **17** |
| 4 | `spring.factories` 在 Boot 3 还有用吗 | **有**，但自动配置那项搬到了 `AutoConfiguration.imports` |
| 5 | `spring.redis.host` 在 Boot 3 还生效吗 | **不生效**，要写 `spring.data.redis.host` |
| 6 | `springfox` 能在 Boot 3 用吗 | **不能**，换 `springdoc-openapi` |
| 7 | JDK 16 之后反射改 `String.value` 报什么错 | `InaccessibleObjectException`，需 `--add-opens` |
| 8 | JDK 11 移除了哪些 Java EE 模块 | JAXB、JAX-WS、JTA、Annotation、Activation |
| 9 | Boot 2.6 之后循环依赖默认怎样 | **禁止**，启动报错 |
| 10 | `**` 在 Boot 3 的 `@GetMapping` 里能放中间吗 | **不能**，只能放末尾（`PathPatternParser`） |

---

## 8. 延伸阅读

| 主题 | 去哪看 |
|---|---|
| 自动配置原理 | **第 9 卷第 10 章** |
| 循环依赖与三级缓存 | **第 9 卷第 4 章** |
| Servlet 规范与包名变更 | **第 9 卷第 1 章** |
| Tomcat 版本差异 | **第 9 卷第 2 章** |
| MyBatis-Plus 的 Boot 3 适配 | **第 8 卷第 7 章** |
| 容器内 JVM 的 JDK 版本坑 | **第 10 卷第 9 章** |
| Spring Boot 官方 Wiki「Spring Boot 3.0 Migration Guide」 | github.com/spring-projects/spring-boot/wiki |
| OpenRewrite 官方 recipe 列表 | docs.openrewrite.org |
| Jakarta EE 9 迁移指南 | jakarta.ee |

---

## 本章小结

```
迁移报错，先按这个顺序查：

① 包名：javax（Java EE 那几个）→ jakarta
   javax.crypto / net / sql / xml / naming / management 不动

② 依赖：springfox → springdoc
        mybatis-plus-boot-starter → mybatis-plus-spring-boot3-starter
        hibernate-validator → 8.x

③ 自动配置：spring.factories → AutoConfiguration.imports

④ 配置项：spring.redis → spring.data.redis
          spring.datasource.initialization-mode → spring.sql.init.mode
          spring.resources → spring.web.resources

⑤ JDK 16+：反射报 InaccessibleObjectException → --add-opens
   JDK 11+：javax.xml.bind 等消失 → 加 jakarta 依赖

⑥ Boot 2.6+：循环依赖默认禁止 → 构造器注入 + 重构

最后一句：
  「迁移的成本，80% 在包名和依赖，20% 在行为变化。」
  「包名靠工具改，行为变化只能靠测试兜。」
```

---

→ 返回 [阅读指南](./00-阅读指南.md)