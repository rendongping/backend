# 第 10 章 · Spring Boot 自动配置与启动流程

> **一句话结论**：**自动配置 = `@SpringBootApplication` 里的 `@EnableAutoConfiguration` + `AutoConfigurationImportSelector` 读取 `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`（2.7 之前的 `spring.factories`）+ 每个配置类的 `@ConditionalOnXxx` 条件装配**。
> **启动流程**：`SpringApplication.run` → 准备 `Environment` → 创建 `ApplicationContext` → `refresh()`（12 步，`onRefresh` 里启动 Tomcat）→ `callRunners`。
> **排查自动配置**：`--debug` 或 `ConditionEvaluationReport` 看「为什么没生效」。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. IoC 容器 `refresh()` 12 步 | 本卷第 3 章 |
| 2. `@Conditional` 原理 | 本卷第 3 章 2.9 |
| 3. `SPI` / `ServiceLoader` | [专题 A 第 6 章](../专题A-工程化与语言进阶/06-反射与注解.md) |

---

## 1. 它解决什么问题

### 1.1 Spring 时代的 XML 地狱

```xml
<!-- 传统 Spring 项目 -->
<bean id="dataSource" class="com.zaxxer.hikari.HikariDataSource">
    <property name="jdbcUrl" value="${jdbc.url}"/>
    <property name="username" value="${jdbc.username}"/>
    <property name="password" value="${jdbc.password}"/>
    <property name="maximumPoolSize" value="${jdbc.pool.max}"/>
</bean>

<bean id="sqlSessionFactory" class="org.mybatis.spring.SqlSessionFactoryBean">
    <property name="dataSource" ref="dataSource"/>
    <property name="mapperLocations" value="classpath:mapper/*.xml"/>
</bean>

<bean class="org.mybatis.spring.mapper.MapperScannerConfigurer">
    <property name="basePackage" value="com.example.mapper"/>
</bean>

<bean id="transactionManager" class="org.springframework.jdbc.datasource.DataSourceTransactionManager">
    <property name="dataSource" ref="dataSource"/>
</bean>

<tx:annotation-driven transaction-manager="transactionManager"/>
<!-- ... 还有 100 行 -->
```

**问题**：

| 问题 | 说明 |
|---|---|
| **样板代码多** | 每个项目都复制粘贴 |
| **版本冲突** | 依赖版本不匹配 → `NoSuchMethodError` |
| **配置分散** | XML / properties / 注解混用 |
| **难以调试** | 不知道哪个 Bean 从哪来 |

**Spring Boot 的价值**：

1. **起步依赖（Starter）**：一行依赖拉齐所有传递依赖
2. **自动配置**：按 classpath 上的类自动装配
3. **内嵌容器**：`java -jar` 直接跑
4. **Actuator**：开箱即用的监控

### 1.2 三个核心注解

```java
@SpringBootApplication
public class Application {
    public static void main(String[] args) {
        SpringApplication.run(Application.class, args);
    }
}
```

**`@SpringBootApplication` 的展开**：

```java
@Target(ElementType.TYPE)
@Retention(RetentionPolicy.RUNTIME)
@Documented
@Inherited
@SpringBootConfiguration          // = @Configuration
@EnableAutoConfiguration          // ★ 自动配置
@ComponentScan(                   // 组件扫描
    excludeFilters = { @Filter(type = FilterType.CUSTOM, classes = TypeExcludeFilter.class),
                        @Filter(type = FilterType.CUSTOM, classes = AutoConfigurationExcludeFilter.class) }
)
public @interface SpringBootApplication {
    @AliasFor(annotation = ComponentScan.class, attribute = "basePackages")
    String[] scanBasePackages() default {};

    @AliasFor(annotation = ComponentScan.class, attribute = "basePackageClasses")
    Class<?>[] scanBasePackageClasses() default {};

    @AliasFor(annotation = EnableAutoConfiguration.class)
    Class<?>[] exclude() default {};

    @AliasFor(annotation = EnableAutoConfiguration.class)
    String[] excludeName() default {};
}
```

**关键**：

- **`@ComponentScan` 默认扫「启动类所在包及子包」**
- **`AutoConfigurationExcludeFilter`**：**排除自动配置类**（避免被 `@ComponentScan` 重复注册）
- **`exclude` / `excludeName`**：排除指定自动配置

---

## 2. 核心原理

### 2.1 `@EnableAutoConfiguration`

```java
@Target(ElementType.TYPE)
@Retention(RetentionPolicy.RUNTIME)
@Documented
@Inherited
@AutoConfigurationPackage        // ★ 记录启动类所在包
@Import(AutoConfigurationImportSelector.class)   // ★ 导入自动配置
public @interface EnableAutoConfiguration {
    String ENABLED_OVERRIDE_PROPERTY = "spring.boot.enableautoconfiguration";
    Class<?>[] exclude() default {};
    String[] excludeName() default {};
}
```

**`@AutoConfigurationPackage`**：

```java
@Target(ElementType.TYPE)
@Retention(RetentionPolicy.RUNTIME)
@Documented
@Inherited
@Import(AutoConfigurationPackages.Registrar.class)
public @interface AutoConfigurationPackage {
    String[] basePackages() default {};
}

static class Registrar implements ImportBeanDefinitionRegistrar {
    @Override
    public void registerBeanDefinitions(AnnotationMetadata metadata, BeanDefinitionRegistry registry) {
        // ★ 把启动类所在包注册为 "AutoConfigurationPackages"
        register(registry, new PackageImports(metadata).getPackageNames().toArray(new String[0]));
    }
}
```

**作用**：**MyBatis / JPA 的 `@EntityScan` / `@MapperScan` 默认从这个包开始扫**。

**`AutoConfigurationImportSelector`**：

```java
public class AutoConfigurationImportSelector implements DeferredImportSelector, BeanClassLoaderAware,
        ResourceLoaderAware, BeanFactoryAware, EnvironmentAware, Ordered {

    @Override
    public String[] selectImports(AnnotationMetadata annotationMetadata) {
        if (!isEnabled(annotationMetadata)) {
            return NO_IMPORTS;
        }
        AutoConfigurationEntry autoConfigurationEntry = getAutoConfigurationEntry(annotationMetadata);
        return StringUtils.toStringArray(autoConfigurationEntry.getConfigurations());
    }

    protected AutoConfigurationEntry getAutoConfigurationEntry(AnnotationMetadata annotationMetadata) {
        if (!isEnabled(annotationMetadata)) {
            return EMPTY_ENTRY;
        }
        // ① 拿注解属性（exclude / excludeName）
        AnnotationAttributes attributes = getAttributes(annotationMetadata);

        // ② ★ 加载候选配置（读 imports 文件）
        List<String> configurations = getCandidateConfigurations(annotationMetadata, attributes);

        // ③ 去重
        configurations = removeDuplicates(configurations);

        // ④ 排除（@EnableAutoConfiguration.exclude）
        Set<String> exclusions = getExclusions(annotationMetadata, attributes);
        checkExcludedClasses(configurations, exclusions);
        configurations.removeAll(exclusions);

        // ⑤ ★ 过滤（@Conditional）
        configurations = getConfigurationClassFilter().filter(configurations);

        // ⑥ 发布事件
        fireAutoConfigurationImportEvents(configurations, exclusions);

        return new AutoConfigurationEntry(configurations, exclusions);
    }

    protected List<String> getCandidateConfigurations(AnnotationMetadata metadata, AnnotationAttributes attributes) {
        // ★ Spring Boot 2.7+ / 3.x
        List<String> configurations = ImportCandidates.load(AutoConfiguration.class, getBeanClassLoader())
                .getCandidates();
        // 旧版本：
        // List<String> configurations = SpringFactoriesLoader.loadFactoryNames(
        //         getSpringFactoriesLoaderFactoryClass(), getBeanClassLoader());
        Assert.notEmpty(configurations,
                "No auto configuration classes found in META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports. ...");
        return configurations;
    }
}
```

### 2.2 自动配置的加载机制（版本演进）

| 版本 | 文件 |
|---|---|
| Spring Boot 1.x ~ 2.6 | `META-INF/spring.factories`（`EnableAutoConfiguration=` 键） |
| **Spring Boot 2.7+** | **`META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`**（一行一个类名） |
| Spring Boot 3.x | 同上（`spring.factories` 的自动配置键已移除） |

**`AutoConfiguration.imports` 示例**（`spring-boot-autoconfigure`）：

```
org.springframework.boot.autoconfigure.admin.SpringApplicationAdminJmxAutoConfiguration
org.springframework.boot.autoconfigure.aop.AopAutoConfiguration
org.springframework.boot.autoconfigure.cache.CacheAutoConfiguration
org.springframework.boot.autoconfigure.data.redis.RedisAutoConfiguration
org.springframework.boot.autoconfigure.jdbc.DataSourceAutoConfiguration
org.springframework.boot.autoconfigure.web.servlet.DispatcherServletAutoConfiguration
org.springframework.boot.autoconfigure.web.servlet.WebMvcAutoConfiguration
org.springframework.boot.autoconfigure.jackson.JacksonAutoConfiguration
...
```

**为什么切换**：

- `spring.factories` 是「一个文件装所有 SPI」，加载慢、易冲突
- `AutoConfiguration.imports` 是「专用文件」，**只装自动配置**，加载快、语义清晰

**`ImportCandidates.load`**：

```java
public static ImportCandidates load(Class<?> annotation, ClassLoader classLoader) {
    String location = String.format("META-INF/spring/%s.imports", annotation.getName());
    Enumeration<URL> urls = classLoader.getResources(location);
    // 读所有 jar 里的这个文件，合并
}
```

### 2.3 `@Conditional` 家族

**自动配置类上全是 `@ConditionalOnXxx`**：

```java
@AutoConfiguration
@ConditionalOnClass({ DataSource.class, EmbeddedDatabaseType.class })
@ConditionalOnMissingBean(type = "io.r2dbc.spi.ConnectionFactory")
@EnableConfigurationProperties(DataSourceProperties.class)
@Import({ DataSourcePoolMetadataProvidersConfiguration.class,
        DataSourceCheckpointRestoreConfiguration.class })
public class DataSourceAutoConfiguration {

    @Configuration(proxyBeanMethods = false)
    @Conditional(PooledDataSourceCondition.class)
    @ConditionalOnMissingBean({ DataSource.class, XADataSource.class })
    @Import({ DataSourceConfiguration.Hikari.class, ... })
    protected static class PooledDataSourceConfiguration { }
}
```

**常用条件注解**：

| 注解 | 含义 |
|---|---|
| **`@ConditionalOnClass`** | classpath 上有指定类 |
| **`@ConditionalOnMissingClass`** | classpath 上没有 |
| **`@ConditionalOnBean`** | 容器里有指定 Bean |
| **`@ConditionalOnMissingBean`** | 容器里没有（**用户自定义优先**） |
| **`@ConditionalOnProperty`** | 配置属性匹配 |
| **`@ConditionalOnResource`** | 资源文件存在 |
| **`@ConditionalOnWebApplication`** | 是 Web 应用（`SERVLET` / `REACTIVE`） |
| **`@ConditionalOnNotWebApplication`** | 不是 Web 应用 |
| **`@ConditionalOnExpression`** | SpEL 表达式为 true |
| **`@ConditionalOnJava`** | JDK 版本 |
| **`@ConditionalOnJndi`** | JNDI 可用 |
| **`@ConditionalOnSingleCandidate`** | 容器里只有一个（或有 `@Primary`） |

**`@ConditionalOnProperty`**：

```java
@ConditionalOnProperty(prefix = "spring.redis", name = "enabled", havingValue = "true", matchIfMissing = true)
```

| 属性 | 含义 |
|---|---|
| `prefix` | 前缀 |
| `name` / `value` | 属性名 |
| `havingValue` | 期望值（空表示「不为 false」） |
| `matchIfMissing` | 属性缺失时是否匹配（默认 `false`） |

**`@ConditionalOnMissingBean` 的重要性**：

**这是 Spring Boot「约定优于配置」的核心**——**用户定义了就用用户的，没定义才用默认的**。

```java
@Bean
@ConditionalOnMissingBean
public ObjectMapper objectMapper() {
    return new ObjectMapper();
}
```

**坑**：**`@ConditionalOnMissingBean` 依赖「Bean 定义顺序」**。如果两个自动配置类都定义了同类型 Bean，**先注册的赢**。所以自动配置类要用 `@AutoConfigureAfter` / `@AutoConfigureBefore` / `@AutoConfigureOrder` 控制顺序。

### 2.4 自动配置类的执行顺序

```java
@AutoConfiguration(after = DataSourceAutoConfiguration.class)
@ConditionalOnClass(SqlSessionFactory.class)
public class MybatisAutoConfiguration { }
```

| 注解 | 作用 |
|---|---|
| `@AutoConfiguration(after = X.class)` | 在 X 之后 |
| `@AutoConfiguration(before = X.class)` | 在 X 之前 |
| `@AutoConfigureOrder(n)` | 数值排序（越小越先） |

**排序结果**：`AutoConfigurationSorter` 按「拓扑 + 优先级」排序。

**为什么需要顺序**：

```java
// ① DataSourceAutoConfiguration 先创建 DataSource
@Bean
@ConditionalOnMissingBean
public DataSource dataSource() { }

// ② MybatisAutoConfiguration 依赖 DataSource
@Bean
@ConditionalOnMissingBean
public SqlSessionFactory sqlSessionFactory(DataSource dataSource) { }   // ★ 需要 dataSource 已注册
```

**如果顺序反了**：`@ConditionalOnMissingBean` 可能误判（`DataSource` 还没注册）。

### 2.5 自定义 Starter

```
my-spring-boot-starter/
├── pom.xml
└── src/main/java/com/example/starter/
    ├── MyProperties.java
    ├── MyService.java
    ├── MyAutoConfiguration.java
    └── META-INF/spring/
        └── org.springframework.boot.autoconfigure.AutoConfiguration.imports
```

**① 配置属性**：

```java
@ConfigurationProperties(prefix = "my")
@Data
public class MyProperties {
    private boolean enabled = true;
    private String endpoint = "http://localhost:8080";
    private int timeout = 3000;
    private int poolSize = 10;
}
```

**② 核心 Bean**：

```java
public class MyService {
    private final MyProperties props;
    public MyService(MyProperties props) { this.props = props; }
    public String hello() { return "hello from " + props.getEndpoint(); }
}
```

**③ 自动配置**：

```java
@AutoConfiguration
@ConditionalOnClass(MyService.class)
@ConditionalOnProperty(prefix = "my", name = "enabled", havingValue = "true", matchIfMissing = true)
@EnableConfigurationProperties(MyProperties.class)
public class MyAutoConfiguration {

    @Bean
    @ConditionalOnMissingBean
    public MyService myService(MyProperties props) {
        return new MyService(props);
    }
}
```

**④ 注册**：

`src/main/resources/META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`：

```
com.example.starter.MyAutoConfiguration
```

**⑤ 使用方**：

```xml
<dependency>
    <groupId>com.example</groupId>
    <artifactId>my-spring-boot-starter</artifactId>
    <version>1.0.0</version>
</dependency>
```

```yaml
my:
  endpoint: http://api.example.com
  timeout: 5000
```

**Starter 命名规范**：

| 类型 | 命名 |
|---|---|
| **官方** | `spring-boot-starter-xxx`（如 `spring-boot-starter-web`） |
| **第三方** | `xxx-spring-boot-starter`（如 `mybatis-spring-boot-starter`） |

**注意**：**Starter 本身不含代码**（只是依赖聚合），**AutoConfigure 模块含代码**。但简单场景可以合并。

### 2.6 `SpringApplication.run` 的启动流程

```java
public static ConfigurableApplicationContext run(Class<?>[] primarySources, String[] args) {
    return new SpringApplication(primarySources).run(args);
}

public ConfigurableApplicationContext run(String... args) {
    long startTime = System.nanoTime();

    // ① 创建 BootstrapContext（Boot 2.4+，用于 BootstrapRegistry）
    DefaultBootstrapContext bootstrapContext = createBootstrapContext();
    ConfigurableApplicationContext context = null;

    // ② 配置 headless（无 GUI）
    configureHeadlessProperty();

    // ③ ★ 加载 SpringApplicationRunListener（通过 spring.factories）
    SpringApplicationRunListeners listeners = getRunListeners(args);
    listeners.starting(bootstrapContext, this.mainApplicationClass);

    try {
        // ④ 解析参数 → ApplicationArguments
        ApplicationArguments applicationArguments = new DefaultApplicationArguments(args);

        // ⑤ ★ 准备 Environment（加载 application.yml / profile / 命令行参数）
        ConfigurableEnvironment environment = prepareEnvironment(listeners, bootstrapContext, applicationArguments);
        configureIgnoreBeanInfo(environment);

        // ⑥ 打印 Banner
        Banner printedBanner = printBanner(environment);

        // ⑦ ★ 创建 ApplicationContext（Servlet / Reactive / 普通）
        context = createApplicationContext();
        context.setApplicationStartup(this.applicationStartup);

        // ⑧ ★ 准备 Context（设置 Environment、注册 Bean、执行 initializers）
        prepareContext(bootstrapContext, context, environment, listeners, applicationArguments, printedBanner);

        // ⑨ ★★ refresh()（IoC 容器 12 步，含启动 Tomcat）
        refreshContext(context);

        // ⑩ refresh 后处理
        afterRefresh(context, applicationArguments);
        Duration timeTakenToStartup = Duration.ofNanos(System.nanoTime() - startTime);

        // ⑪ 发布 started 事件
        listeners.started(context, timeTakenToStartup);

        // ⑫ ★ 执行 ApplicationRunner / CommandLineRunner
        callRunners(context, applicationArguments);
    } catch (Throwable ex) {
        handleRunFailure(context, ex, listeners);
        throw new IllegalStateException(ex);
    }

    try {
        Duration timeTakenToReady = Duration.ofNanos(System.nanoTime() - startTime);
        // ⑬ 发布 ready 事件
        listeners.ready(context, timeTakenToReady);
    } catch (Throwable ex) {
        handleRunFailure(context, ex, null);
        throw new IllegalStateException(ex);
    }
    return context;
}
```

**分步详解**：

#### ⑤ `prepareEnvironment`

```java
private ConfigurableEnvironment prepareEnvironment(SpringApplicationRunListeners listeners,
        DefaultBootstrapContext bootstrapContext, ApplicationArguments applicationArguments) {

    // ① 创建或获取 Environment
    ConfigurableEnvironment environment = getOrCreateEnvironment();

    // ② 配置（命令行参数、profile）
    configureEnvironment(environment, applicationArguments.getSourceArgs());

    // ③ 绑定 spring.main.* 到 SpringApplication
    ConfigurationPropertySources.attach(environment);

    // ④ ★ 发布 environmentPrepared（ConfigDataEnvironmentPostProcessor 在这里加载 application.yml）
    listeners.environmentPrepared(bootstrapContext, environment);

    // ⑤ 默认 profile
    DefaultPropertiesPropertySource.moveToEnd(environment);
    bindToSpringApplication(environment);
    if (!this.isCustomEnvironment) {
        environment = convertEnvironment(environment);
    }

    // ⑥ 绑定 ConfigurationPropertySources
    ConfigurationPropertySources.attach(environment);
    return environment;
}
```

**`ConfigDataEnvironmentPostProcessor`** 负责加载：

```
① classpath:/application.properties
② classpath:/application.yml
③ classpath:/application-{profile}.properties
④ classpath:/application-{profile}.yml
⑤ file:./config/application.yml（优先级更高）
⑥ 命令行参数（--server.port=8080）
⑦ SPRING_APPLICATION_JSON 环境变量
```

**优先级**（从高到低）：

```
① 命令行参数
② SPRING_APPLICATION_JSON
③ ServletConfig / ServletContext 参数
④ JNDI
⑤ Java System properties
⑥ OS 环境变量
⑦ application-{profile}.yml（jar 外）
⑧ application-{profile}.yml（jar 内）
⑨ application.yml（jar 外）
⑩ application.yml（jar 内）
⑪ @PropertySource
⑫ 默认属性
```

#### ⑦ `createApplicationContext`

```java
protected ConfigurableApplicationContext createApplicationContext() {
    return this.applicationContextFactory.create(this.webApplicationType);
}
```

**`WebApplicationType` 的推断**：

```java
static WebApplicationType deduceFromClasspath() {
    if (ClassUtils.isPresent(WEBFLUX_INDICATOR_CLASS, null)
            && !ClassUtils.isPresent(WEBMVC_INDICATOR_CLASS, null)
            && !ClassUtils.isPresent(JERSEY_INDICATOR_CLASS, null)) {
        return WebApplicationType.REACTIVE;
    }
    for (String className : SERVLET_INDICATOR_CLASSES) {
        if (!ClassUtils.isPresent(className, null)) {
            return WebApplicationType.NONE;
        }
    }
    return WebApplicationType.SERVLET;
}
```

| 类型 | 条件 | Context |
|---|---|---|
| `SERVLET` | 有 `jakarta.servlet.Servlet` + `ConfigurableWebApplicationContext` | `AnnotationConfigServletWebServerApplicationContext` |
| `REACTIVE` | 有 WebFlux 且无 WebMVC | `AnnotationConfigReactiveWebServerApplicationContext` |
| `NONE` | 都没有 | `AnnotationConfigApplicationContext` |

#### ⑧ `prepareContext`

```java
private void prepareContext(DefaultBootstrapContext bootstrapContext, ConfigurableApplicationContext context,
        ConfigurableEnvironment environment, SpringApplicationRunListeners listeners,
        ApplicationArguments applicationArguments, Banner printedBanner) {

    // ① 设置 Environment
    context.setEnvironment(environment);
    postProcessApplicationContext(context);

    // ② ★ 执行 ApplicationContextInitializer（可在此加 BeanFactoryPostProcessor）
    applyInitializers(context);

    // ③ 发布 contextPrepared
    listeners.contextPrepared(context);

    // ④ 注册 springApplicationArguments / springBootBanner
    if (this.logStartupInfo) { logStartupInfo(context.getParent() == null); ... }
    context.getBeanFactory().registerSingleton("springApplicationArguments", applicationArguments);
    if (printedBanner != null) {
        context.getBeanFactory().registerSingleton("springBootBanner", printedBanner);
    }

    // ⑤ ★ 注册主配置类（primarySources，即启动类）
    Set<Object> sources = getAllSources();
    load(context, sources.toArray(new Object[0]));
    listeners.contextLoaded(context);
}
```

**`load`** → `BeanDefinitionLoader` 把启动类注册为 `BeanDefinition`（`@SpringBootApplication` 的 `@ComponentScan` 从这里开始）。

#### ⑨ `refreshContext` → `refresh()`

**`AbstractApplicationContext.refresh()` 12 步**（本卷第 3 章 2.3）：

```java
public void refresh() throws BeansException, IllegalStateException {
    synchronized (this.startupShutdownMonitor) {
        prepareRefresh();                               // ①
        ConfigurableListableBeanFactory beanFactory = obtainFreshBeanFactory();   // ②
        prepareBeanFactory(beanFactory);                // ③
        try {
            postProcessBeanFactory(beanFactory);        // ④
            invokeBeanFactoryPostProcessors(beanFactory);   // ⑤
            registerBeanPostProcessors(beanFactory);    // ⑥
            initMessageSource();                        // ⑦
            initApplicationEventMulticaster();          // ⑧
            onRefresh();                                // ⑨ ★ 启动 Tomcat
            registerListeners();                        // ⑩
            finishBeanFactoryInitialization(beanFactory);   // ⑪ ★ 实例化所有单例
            finishRefresh();                            // ⑫
        } catch (BeansException ex) {
            destroyBeans();
            cancelRefresh(ex);
            throw ex;
        }
    }
}
```

**⑨ `onRefresh` → `ServletWebServerApplicationContext.createWebServer`**：

```java
protected void onRefresh() {
    super.onRefresh();
    try {
        createWebServer();   // ★ 创建并启动 Tomcat
    } catch (Throwable ex) {
        throw new ApplicationContextException("Unable to start web server", ex);
    }
}

private void createWebServer() {
    WebServer webServer = this.webServer;
    ServletContext servletContext = getServletContext();
    if (webServer == null && servletContext == null) {
        // ① 找 ServletWebServerFactory（Tomcat/Jetty/Undertow）
        ServletWebServerFactory factory = getWebServerFactory();
        // ② 创建 WebServer（Tomcat 在这里 new Tomcat() + start()）
        this.webServer = factory.getWebServer(getSelfInitializer());
        getBeanFactory().registerSingleton("webServerGracefulShutdown", ...);
    }
    // ...
}
```

**`getSelfInitializer()`** 返回一个 `ServletContextInitializer`，它在 `ServletContext` 初始化时：

```java
private void selfInitialize(ServletContext servletContext) throws ServletException {
    prepareWebApplicationContext(servletContext);
    registerApplicationScope(servletContext);
    WebApplicationContextUtils.registerEnvironmentBeans(getBeanFactory(), servletContext);

    // ★ 把所有 ServletContextInitializer Bean 应用到 ServletContext
    // （包括 DispatcherServlet 的注册）
    for (ServletContextInitializer beans : getServletContextInitializerBeans()) {
        beans.onStartup(servletContext);
    }
}
```

**`DispatcherServletRegistrationBean`** 在这里把 `DispatcherServlet` 注册到 Tomcat。

**关键**：**Tomcat 在 `onRefresh` 启动，但 `DispatcherServlet` 的 `init()` 是懒加载**（第一次请求或 `loadOnStartup>=0`）。

#### ⑫ `callRunners`

```java
private void callRunners(ApplicationContext context, ApplicationArguments args) {
    List<Object> runners = new ArrayList<>();
    runners.addAll(context.getBeansOfType(ApplicationRunner.class).values());
    runners.addAll(context.getBeansOfType(CommandLineRunner.class).values());
    AnnotationAwareOrderComparator.sort(runners);
    for (Object runner : new LinkedHashSet<>(runners)) {
        if (runner instanceof ApplicationRunner applicationRunner) {
            callRunner(applicationRunner, args);
        }
        if (runner instanceof CommandLineRunner commandLineRunner) {
            callRunner(commandLineRunner, args);
        }
    }
}
```

**`ApplicationRunner` vs `CommandLineRunner`**：

| | `ApplicationRunner` | `CommandLineRunner` |
|---|---|---|
| 参数 | `ApplicationArguments`（可解析 `--key=value`） | `String...`（原始数组） |
| 推荐 | ✅ | 简单场景 |

**执行时机**：**`refresh()` 完成之后**，**`ready` 事件之前**。

**坑**：**Runner 里抛异常会导致启动失败**（`handleRunFailure`）。**需要幂等 + 异常捕获**。

### 2.7 启动事件顺序

```
① ApplicationStartingEvent            （run 开始）
② ApplicationEnvironmentPreparedEvent （Environment 就绪）
③ ApplicationContextInitializedEvent  （Context 创建，Initializer 执行前）
④ ApplicationPreparedEvent            （BeanDefinition 加载完，refresh 前）
⑤ ContextRefreshedEvent               （refresh 完成，Bean 实例化完）
⑥ WebServerInitializedEvent           （Tomcat 启动完成，端口可用）
⑦ ApplicationStartedEvent             （started 事件）
⑧ ApplicationReadyEvent               （ready 事件，可接流量）
⑨ ApplicationFailedEvent              （失败时）
```

**`ApplicationStartedEvent` vs `ApplicationReadyEvent`**：

| | Started | Ready |
|---|---|---|
| 时机 | `refresh()` + `callRunners` 之后 | `listeners.ready()` |
| 用途 | 一般不用 | **初始化缓存、注册到注册中心** |

**推荐**：**用 `ApplicationReadyEvent` 做「启动后初始化」**（此时 Runner 已执行完）。

### 2.8 配置绑定

#### `@ConfigurationProperties` vs `@Value`

| | `@ConfigurationProperties` | `@Value` |
|---|---|---|
| 批量绑定 | ✅（前缀） | ❌（逐个） |
| 松散绑定 | ✅（`my-name` / `myName` / `MY_NAME`） | ❌ |
| 类型转换 | ✅（复杂类型） | 有限 |
| 校验 | ✅（`@Validated` + JSR-303） | ❌ |
| SpEL | ❌ | ✅ |
| 推荐 | **✅ 首选** | 简单单值 |

```java
@ConfigurationProperties(prefix = "app.datasource")
@Validated
@Data
public class AppDataSourceProperties {
    @NotBlank
    private String url;

    @NotBlank
    private String username;

    @Min(1) @Max(100)
    private int poolSize = 10;

    private Duration timeout = Duration.ofSeconds(3);
    private DataSize maxSize = DataSize.ofMegabytes(10);

    private final Pool pool = new Pool();

    @Data
    public static class Pool {
        private int min = 1;
        private int max = 20;
    }
}
```

**注册方式**：

```java
// ① @EnableConfigurationProperties
@Configuration
@EnableConfigurationProperties(AppDataSourceProperties.class)
public class AppConfig { }

// ② @ConfigurationPropertiesScan（Boot 2.2+）
@SpringBootApplication
@ConfigurationPropertiesScan
public class Application { }

// ③ @Component + @ConfigurationProperties
@Component
@ConfigurationProperties(prefix = "app.datasource")
public class AppDataSourceProperties { }
```

**推荐**：**`@ConfigurationPropertiesScan`**（不用逐个 `@EnableConfigurationProperties`）。

#### 松散绑定（Relaxed Binding）

```yaml
app:
  data-source:
    pool-size: 10
```

```java
private int poolSize;   // ✅ 能绑定（kebab-case / camelCase / UPPER_UNDERSCORE）
```

**支持的格式**：

```
app.data-source.pool-size   （kebab-case，推荐）
app.dataSource.poolSize     （camelCase）
app.data_source.pool_size   （snake_case）
APP_DATA_SOURCE_POOL_SIZE   （环境变量）
```

#### 配置元数据

```xml
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-configuration-processor</artifactId>
    <optional>true</optional>
</dependency>
```

**作用**：生成 `META-INF/spring-configuration-metadata.json`，**IDEA 里写 yml 有提示**。

### 2.9 Profile

```yaml
# application.yml
spring:
  profiles:
    active: dev

---
spring:
  config:
    activate:
      on-profile: dev
server:
  port: 8080

---
spring:
  config:
    activate:
      on-profile: prod
server:
  port: 80
```

**激活方式**（优先级从高到低）：

```
① 命令行 --spring.profiles.active=prod
② JVM 参数 -Dspring.profiles.active=prod
③ 环境变量 SPRING_PROFILES_ACTIVE=prod
④ application.yml 里 spring.profiles.active
⑤ @ActiveProfiles（测试）
```

**`@Profile`**：

```java
@Configuration
@Profile("dev")
public class DevConfig {
    @Bean
    public DataSource dataSource() { return new EmbeddedDatabaseBuilder()...; }
}

@Configuration
@Profile("!dev")   // 非 dev
public class ProdConfig { }
```

**坑**：**`spring.profiles.active` 写在 `application-{profile}.yml` 里无效**（鸡生蛋问题）。

### 2.10 内嵌 Tomcat 的配置

```yaml
server:
  port: 8080
  servlet:
    context-path: /api
    encoding:
      charset: UTF-8
      force: true
  tomcat:
    threads:
      max: 200
      min-spare: 10
    accept-count: 100
    max-connections: 8192
    connection-timeout: 20s
    uri-encoding: UTF-8
    max-swallow-size: 2MB
    basedir: /tmp/tomcat
  compression:
    enabled: true
    mime-types: application/json,text/html,text/css,application/javascript
    min-response-size: 2KB
  shutdown: graceful
spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
```

**`server.shutdown=graceful`**：**优雅停机**（等待进行中的请求完成）。

**原理**：`WebServerGracefulShutdownLifecycle` 在 `ContextClosedEvent` 时调用 `webServer.shutDownGracefully()`。

### 2.11 条件评估报告（排查自动配置）

```bash
java -jar app.jar --debug
```

**输出**：

```
============================
CONDITIONS EVALUATION REPORT
============================

Positive matches:
-----------------
   DataSourceAutoConfiguration matched:
      - @ConditionalOnClass found required classes 'javax.sql.DataSource', 'org.springframework.jdbc.datasource.embedded.EmbeddedDatabaseType' (OnClassCondition)

Negative matches:
-----------------
   RedisAutoConfiguration did not match:
      - @ConditionalOnClass did not find required class 'org.springframework.data.redis.core.RedisOperations' (OnClassCondition)

Exclusions:
-----------
   None

Unconditional classes:
----------------------
   org.springframework.boot.autoconfigure.context.ConfigurationPropertiesAutoConfiguration
```

**Actuator 端点**：

```bash
curl localhost:8080/actuator/conditions
curl localhost:8080/actuator/beans
curl localhost:8080/actuator/configprops
curl localhost:8080/actuator/env
curl localhost:8080/actuator/mappings
```

---

## 3. 正确用法

### 3.1 标准启动类

```java
@SpringBootApplication
@EnableConfigurationProperties
@MapperScan("com.example.mapper")
public class Application {
    public static void main(String[] args) {
        SpringApplication app = new SpringApplication(Application.class);
        app.setBannerMode(Banner.Mode.OFF);
        app.setLazyInitialization(false);   // ★ 生产环境不要开懒加载
        app.run(args);
    }
}
```

### 3.2 排除自动配置

```java
// ① 注解排除
@SpringBootApplication(exclude = { DataSourceAutoConfiguration.class })
public class Application { }

// ② 配置排除
spring:
  autoconfigure:
    exclude:
      - org.springframework.boot.autoconfigure.jdbc.DataSourceAutoConfiguration
```

### 3.3 覆盖默认 Bean

```java
@Configuration
public class MyConfig {
    // ★ 用户定义优先（@ConditionalOnMissingBean 生效）
    @Bean
    public ObjectMapper objectMapper() {
        return new ObjectMapper()
                .configure(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES, false)
                .registerModule(new JavaTimeModule())
                .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
    }
}
```

### 3.4 启动后初始化

```java
@Component
@Slf4j
@RequiredArgsConstructor
public class StartupInitializer implements ApplicationRunner {

    private final DictCache dictCache;
    private final ConfigService configService;

    @Override
    public void run(ApplicationArguments args) throws Exception {
        try {
            dictCache.warmUp();
            configService.refresh();
            log.info("启动初始化完成");
        } catch (Exception e) {
            log.error("启动初始化失败", e);
            // ★ 视情况决定是否让启动失败
            // throw e;
        }
    }
}
```

**或用事件**：

```java
@Component
public class ReadyListener {
    @EventListener(ApplicationReadyEvent.class)
    public void onReady() {
        // 此时 Runner 已执行完，可以接流量
    }
}
```

### 3.5 自定义 `ApplicationContextInitializer`

```java
public class MyInitializer implements ApplicationContextInitializer<ConfigurableApplicationContext> {
    @Override
    public void initialize(ConfigurableApplicationContext ctx) {
        ctx.getEnvironment().getPropertySources().addFirst(
                new MapPropertySource("mySource", Map.of("app.name", "demo")));
    }
}

// 注册（Boot 3.x 用 spring.factories 仍支持 Initializer）
// META-INF/spring.factories:
// org.springframework.context.ApplicationContextInitializer=com.example.MyInitializer
```

### 3.6 生产配置清单

```
□ 是否排除了不需要的自动配置（减少启动时间）
□ 是否用 @ConfigurationProperties 而非散落的 @Value
□ 是否加了 spring-boot-configuration-processor（IDE 提示）
□ 是否配置了优雅停机（server.shutdown=graceful）
□ 是否配置了 Actuator 健康检查
□ 是否禁止了懒加载（生产）
□ 是否配置了 profile（dev/test/prod）
□ 启动初始化是否幂等 + 异常可控
□ 是否关闭了 banner / 减少了启动日志
□ 是否配置了 JVM 参数（-Xmx / -XX:+UseG1GC）
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Boot 1.0 | `spring.factories` |
| Boot 2.0 | `WebApplicationType`、`BootstrapContext`（2.4） |
| **Boot 2.4** | **`spring.config.import`、`ConfigData` API**（`spring.profiles` 语法变化） |
| **Boot 2.6** | **默认禁止循环依赖** |
| **Boot 2.7** | **`AutoConfiguration.imports` 取代 `spring.factories`** |
| **Boot 3.0** | **`jakarta.*`、JDK 17+、`spring.factories` 的自动配置键移除** |
| Boot 3.1 | `@HttpExchange`、`Testcontainers` 支持 |
| Boot 3.2 | 虚拟线程支持（`spring.threads.virtual.enabled=true`） |

**Boot 2.4 的配置变化**：

```yaml
# 2.3 及之前
spring:
  profiles:
    active: dev
---
spring:
  profiles: dev
server:
  port: 8080

# 2.4+
spring:
  config:
    activate:
      on-profile: dev
```

### 4.1 Boot 2.x → 3.x 迁移清单

```
□ javax.* → jakarta.*（servlet / validation / persistence / annotation）
□ JDK 8/11 → JDK 17+
□ spring.factories 的 EnableAutoConfiguration → AutoConfiguration.imports
□ spring.profiles → spring.config.activate.on-profile
□ WebSecurityConfigurerAdapter → SecurityFilterChain（Spring Security 6）
□ antMatchers → requestMatchers
□ @RequestMapping 的 PathPatternParser 行为变化（/order/** 匹配 /order）
□ Trailing slash 匹配默认关闭（/order/ ≠ /order）
□ Spring Cloud 版本对应（2022.x）
```

---

## 5. 对比与选型

### 5.1 Starter vs 普通依赖

| | Starter | 普通依赖 |
|---|---|---|
| 内容 | 依赖聚合 + 自动配置 | 只有代码 |
| 版本管理 | 统一（parent BOM） | 需自己管理 |
| 开箱即用 | ✅ | ❌ |

### 5.2 `@ConfigurationProperties` vs `@Value`

见 2.8。**优先 `@ConfigurationProperties`**。

### 5.3 `ApplicationRunner` vs `CommandLineRunner` vs `@EventListener(Ready)`

| | `ApplicationRunner` | `CommandLineRunner` | `@EventListener(ApplicationReadyEvent)` |
|---|---|---|---|
| 时机 | `refresh` 后 | 同左 | `ready`（更晚） |
| 参数 | `ApplicationArguments` | `String[]` | 事件对象 |
| 顺序 | `@Order` | `@Order` | `@Order` |
| 推荐 | ✅ | 简单场景 | 需要「完全就绪」时 |

---

## 6. 常见坑

### 6.1 坑一：`@ComponentScan` 范围不对

```java
// 启动类在 com.example.app
package com.example.app;
@SpringBootApplication
public class Application { }

// 其他包
package com.example.service;   // ❌ 不在 com.example.app 下，扫不到
@Service
public class UserService { }
```

**修复**：

```java
@SpringBootApplication(scanBasePackages = "com.example")
```

**规范**：**启动类放在最外层包**（`com.example`）。

### 6.2 坑二：`@ConditionalOnMissingBean` 失效

**原因**：**自动配置类先于用户配置执行**（`@ConditionalOnMissingBean` 判断时用户 Bean 还没注册）。

**修复**：**用户配置用 `@AutoConfigureBefore` / 确保自动配置类 `after`**。

**更常见的原因**：**用户 Bean 定义在 `@Bean` 方法里，但自动配置类也定义了同类型 Bean，且自动配置先执行**。

**Spring Boot 的保证**：**用户配置（`@Configuration`）总是在自动配置之前处理**（`ConfigurationClassParser` 先处理用户类，再处理 `DeferredImportSelector` 导入的自动配置）。

**`DeferredImportSelector` 的 `deferred` 是关键**——它保证自动配置在**所有用户配置解析完之后**才处理。

### 6.3 坑三：`spring.factories` 里写了但没生效（Boot 2.7+）

**原因**：2.7+ 自动配置改从 `AutoConfiguration.imports` 读，`spring.factories` 的 `EnableAutoConfiguration` 键被忽略（3.x 完全移除）。

**修复**：迁移到 `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`。

### 6.4 坑四：`@ConfigurationProperties` 不生效

**原因**：

```
① 没加 @EnableConfigurationProperties / @ConfigurationPropertiesScan / @Component
② prefix 写错
③ 字段没有 setter（用 @Data 或 @Setter）
④ 用了 final 字段且没有构造器绑定（需 @ConstructorBinding）
⑤ 类型不支持（如自定义类没有 Converter）
```

### 6.5 坑五：`application.yml` 不生效

**排查**：

```
① 文件名是 application.yml（不是 application.yaml 拼错）
② 位置在 src/main/resources
③ profile 激活对不对
④ 有没有被 spring.config.location 覆盖
⑤ 缩进错误（yml 对缩进敏感）
⑥ 有没有被 @PropertySource 覆盖
```

**看实际生效配置**：`/actuator/env`。

### 6.6 坑六：`application.yml` 里 `spring.profiles.active` 不生效

**原因**：`spring.profiles.active` 不能在 `application-{profile}.yml` 里设置（鸡生蛋）。

**修复**：写在 `application.yml` 或命令行。

### 6.7 坑七：启动慢

**排查**：

```
① 打开 --debug 看条件评估耗时
② 用 /actuator/startup（需配置 ApplicationStartup）
③ 检查是否有大量 @ComponentScan
④ 检查是否有慢的 @PostConstruct / Runner
⑤ 检查是否有外部依赖连接超时（DB / Redis / 注册中心）
```

**优化**：

```java
// ① 开启启动耗时记录
SpringApplication app = new SpringApplication(Application.class);
app.setApplicationStartup(new BufferingApplicationStartup(2048));

// ② 懒加载（不推荐生产）
spring.main.lazy-initialization=true
```

### 6.8 坑八：`@Bean` 方法互相调用导致多实例

```java
@Configuration
public class AppConfig {
    @Bean
    public A a() { return new A(b()); }   // ⚠️ 如果 proxyBeanMethods=false，b() 会 new 一个新 B

    @Bean
    public B b() { return new B(); }
}
```

**`proxyBeanMethods`**：

| 值 | 行为 |
|---|---|
| `true`（默认） | CGLIB 代理，`b()` 返回容器里的单例 |
| `false` | 直接调用，每次 `new` |

**Boot 2.2+ 的自动配置类用 `@Configuration(proxyBeanMethods = false)`**（避免代理开销）。

**用户配置类**：**如果 `@Bean` 方法之间互相调用，必须 `proxyBeanMethods=true`**。

### 6.9 坑九：`@Autowired` 在 `@Configuration` 里注入失败

**原因**：`@Configuration` 本身是 Bean，可以注入。但如果**在 `@Bean` 方法参数里注入**，更清晰。

### 6.10 坑十：`CommandLineRunner` 抛异常导致启动失败

```java
@Component
public class MyRunner implements CommandLineRunner {
    public void run(String... args) {
        throw new RuntimeException("失败");   // ❌ 应用启动失败
    }
}
```

**修复**：`try-catch` 或改用 `@EventListener(ApplicationReadyEvent.class)`（异常不会导致启动失败）。

### 6.11 坑十一：`spring-boot-starter-web` 与 `spring-boot-starter-webflux` 同时引入

**结果**：**默认用 Servlet（WebMVC）**（`WebApplicationType.deduceFromClasspath` 优先 SERVLET）。

**修复**：只引一个，或显式 `spring.main.web-application-type=reactive`。

### 6.12 坑十二：内嵌 Tomcat 端口占用

```
Port 8080 was already in use.
```

**修复**：`server.port=0`（随机端口）或换端口。

### 6.13 坑十三：`@SpringBootApplication` 重复

**原因**：多个模块都有 `@SpringBootApplication`，被 `@ComponentScan` 扫到。

**修复**：**启动类不要放在被扫描的包里**，或用 `@SpringBootConfiguration` 替代。

### 6.14 坑十四：`spring-boot-maven-plugin` 打包后 `no main manifest attribute`

**原因**：没配置 `repackage`。

**修复**：

```xml
<plugin>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-maven-plugin</artifactId>
    <executions>
        <execution>
            <goals><goal>repackage</goal></goals>
        </execution>
    </executions>
</plugin>
```

---

## 7. 自测

### 概念问

1. `@SpringBootApplication` 展开后是哪三个注解？
2. 自动配置类是从哪个文件加载的？（2.6 / 2.7+ / 3.x）
3. `SpringApplication.run` 的主要步骤？

### 对比问

4. `spring.factories` 和 `AutoConfiguration.imports` 的区别？
5. `@ConfigurationProperties` 和 `@Value` 的区别？
6. `ApplicationRunner` / `CommandLineRunner` / `ApplicationReadyEvent` 的区别？

### 场景问

7. 「自定义的 Bean 没覆盖自动配置的默认 Bean」——为什么？
8. 「写了 Starter 但没生效」——怎么排查？
9. 「启动很慢」——怎么定位？

### 参考答案要点

1. `@SpringBootConfiguration`（= `@Configuration`）、`@EnableAutoConfiguration`、`@ComponentScan`（含 `TypeExcludeFilter` 和 `AutoConfigurationExcludeFilter`）。
2. Boot 1.x~2.6：`META-INF/spring.factories` 的 `org.springframework.boot.autoconfigure.EnableAutoConfiguration` 键；Boot 2.7+：`META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`；Boot 3.x 同 2.7+（`spring.factories` 键已移除）。
3. ① 创建 `BootstrapContext`；② 加载 `SpringApplicationRunListener`；③ `prepareEnvironment`（加载配置）；④ 打印 Banner；⑤ `createApplicationContext`；⑥ `prepareContext`（Initializer + 注册启动类）；⑦ `refresh()`（12 步，`onRefresh` 启动 Tomcat）；⑧ `afterRefresh`；⑨ 发布 `started`；⑩ `callRunners`；⑪ 发布 `ready`。
4. `spring.factories` 是通用 SPI 文件（一个文件装所有扩展点），加载慢；`AutoConfiguration.imports` 是专用文件（只装自动配置），一行一个类名，加载快，语义清晰。2.7 引入，3.0 移除 `spring.factories` 的自动配置键。
5. `@ConfigurationProperties` 支持批量绑定、松散绑定、复杂类型、JSR-303 校验、IDE 提示；`@Value` 只支持单值 + SpEL。优先 `@ConfigurationProperties`。
6. `ApplicationRunner` / `CommandLineRunner` 在 `refresh()` 后执行（`ready` 之前），异常会导致启动失败；`ApplicationReadyEvent` 在 `ready` 时触发（更晚），异常不影响启动。
7. ① 用户配置里用了 `@Bean` 但类型不匹配（泛型/子类）；② 自动配置类用了 `@ConditionalOnMissingBean` 但判断时用户 Bean 未注册（`DeferredImportSelector` 保证用户配置先解析，但 `@Bean` 方法可能后实例化）；③ 用户配置类没被扫描到；④ 自动配置类没有 `@ConditionalOnMissingBean`。
8. ① 检查 `AutoConfiguration.imports` 文件路径和内容；② 检查 `@AutoConfiguration` 注解；③ `--debug` 看条件评估报告（Negative matches）；④ 检查 `@ConditionalOnClass` 的类是否在 classpath；⑤ 检查 `@ConditionalOnProperty` 的配置；⑥ 检查 jar 里是否包含该文件（`jar tf`）。
9. ① `--debug` 看条件评估；② `BufferingApplicationStartup` + `/actuator/startup`；③ 检查 `@ComponentScan` 范围；④ 检查 `@PostConstruct` / Runner 的耗时；⑤ 检查外部依赖（DB/Redis/注册中心）连接超时；⑥ 检查 `spring.main.lazy-initialization`。

---

## 8. 延伸阅读

- 上一章：拦截器、过滤器与 AOP 执行顺序
- 下一章：RESTful 设计与接口规范
- Spring Boot 官方文档「Auto-configuration」
- 《Spring Boot 编程思想》第 5 章
- 本卷第 3 章：IoC 容器与 `refresh()` 12 步
- 本卷第 2 章：Tomcat 架构

---

**下一章** → [第 11 章 · RESTful 设计与接口规范](11-RESTful设计与接口规范.md)