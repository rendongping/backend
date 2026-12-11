# 第 3 章 · Spring IoC 容器与 Bean 生命周期

> **一句话结论**：**IoC 容器 = `Map<String, BeanDefinition>` + `Map<String, Object>`**。
> **`refresh()` 的 12 步 = 准备环境 → 注册 `BeanFactoryPostProcessor` → 实例化所有非懒加载单例（含 13 个生命周期节点）**。
> **`BeanPostProcessor` 是 Spring 最强大的扩展点**——AOP、`@Autowired`、`@PostConstruct`、`@Async` 全靠它。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 反射（`Class.forName` / 构造器调用 / `getDeclaredFields`） | [专题 A 第 6 章](../专题A-工程化与语言进阶/06-反射与注解.md) |
| 2. 注解与元注解（`@Retention` / `@Target`） | [专题 A 第 6 章](../专题A-工程化与语言进阶/06-反射与注解.md) |
| 3. 类的加载过程 | 第 6 卷第 1 章 |
| 4. `ConcurrentHashMap` | 第 3 卷第 4 章 |

---

## 1. 它解决什么问题

### 1.1 手动 `new` 的问题

```java
// 没有 IoC 的世界
public class OrderService {
    private UserService userService = new UserServiceImpl(
            new UserDaoImpl(new HikariDataSource(...)));
    private OrderDao orderDao = new OrderDaoImpl(new HikariDataSource(...));
    // ...
}
```

| 问题 | 说明 |
|---|---|
| **强耦合** | `OrderService` 硬依赖具体实现类 |
| **重复创建** | 每个用到的地方都 `new` 一次（`DataSource` 会创建 N 个） |
| **无法替换** | 想换成 `MockUserService` 测试，得改代码 |
| **生命周期难管** | 谁负责关闭 `DataSource`？ |
| **横切逻辑无处放** | 事务、日志要写进每个方法 |

**IoC（控制反转）**：**对象的创建权和依赖关系的装配权，从代码交给容器**。

**DI（依赖注入）**：IoC 的实现方式——**容器把依赖「推」给对象**。

### 1.2 IoC 带来的能力

| 能力 | 实现 |
|---|---|
| **解耦** | 面向接口编程，实现类由配置决定 |
| **单例管理** | 一个 `DataSource` 全应用共享 |
| **生命周期** | 统一创建、初始化、销毁 |
| **AOP 增强** | 代理对象替换原始对象（事务、缓存、日志） |
| **测试** | 可注入 Mock |

---

## 2. 核心原理

### 2.1 `BeanFactory` vs `ApplicationContext`

```
BeanFactory（最底层接口）
   ├── getBean / containsBean / isSingleton / getType ...
   ├── ListableBeanFactory（可枚举）
   └── HierarchicalBeanFactory（父子容器）

ApplicationContext extends ListableBeanFactory, HierarchicalBeanFactory,
        MessageSource,          // 国际化
        ApplicationEventPublisher,  // 事件
        ResourcePatternResolver,    // 资源加载
        EnvironmentCapable          // 环境/配置
```

| 维度 | `BeanFactory` | `ApplicationContext` |
|---|---|---|
| 定位 | **IoC 最小内核** | **完整应用上下文** |
| 懒加载 | **默认懒加载**（`getBean` 才创建） | **默认预实例化**（`refresh()` 时创建所有单例） |
| `BeanPostProcessor` | **需要手动注册** | **自动注册** |
| `BeanFactoryPostProcessor` | 需手动 | 自动 |
| 国际化 / 事件 / 资源 | ❌ | ✅ |
| 实际使用 | 几乎不用 | **全部用这个** |

**关键**：`ApplicationContext` 内部**持有一个 `DefaultListableBeanFactory`**（`getBeanFactory()`），所有 Bean 管理能力都委派给它。

```java
public abstract class AbstractApplicationContext extends DefaultResourceLoader
        implements ConfigurableApplicationContext {
    private final DefaultListableBeanFactory beanFactory;   // 真正的容器
}
```

**`ApplicationContext` 的类型**：

| 类型 | 场景 |
|---|---|
| `AnnotationConfigApplicationContext` | 纯注解（Java Config） |
| `ClassPathXmlApplicationContext` | XML |
| `AnnotationConfigServletWebServerApplicationContext` | **Spring Boot Web**（内嵌 Tomcat） |
| `AnnotationConfigReactiveWebServerApplicationContext` | WebFlux |

### 2.2 `refresh()` 的 12 步

```java
public void refresh() throws BeansException, IllegalStateException {
    synchronized (this.startupShutdownMonitor) {
        // ① 准备刷新：记录启动时间、初始化 PropertySource、校验必需属性
        prepareRefresh();

        // ② 获取 BeanFactory（新建 or 复用），加载 BeanDefinition
        ConfigurableListableBeanFactory beanFactory = obtainFreshBeanFactory();

        // ③ 准备 BeanFactory：设置类加载器、SpEL 解析器、注册 3 个内置 Bean
        //    （ApplicationContext / BeanFactory / ResourceLoader / ApplicationEventPublisher）
        //    注册 Environment、ApplicationListenerDetector 等
        prepareBeanFactory(beanFactory);

        try {
            // ④ 子类扩展点：允许在 BeanDefinition 加载后、Bean 实例化前修改 BeanFactory
            //    Web 容器在这里注册 ServletContext 相关的 scope 和 Bean
            postProcessBeanFactory(beanFactory);

            // ⑤ ★ 执行所有 BeanFactoryPostProcessor
            //    ConfigurationClassPostProcessor 在这里解析 @Configuration / @ComponentScan / @Import
            //    → 扫描出所有 BeanDefinition 并注册
            invokeBeanFactoryPostProcessors(beanFactory);

            // ⑥ 注册所有 BeanPostProcessor（只是注册，还没执行）
            registerBeanPostProcessors(beanFactory);

            // ⑦ 初始化 MessageSource（国际化）
            initMessageSource();

            // ⑧ 初始化 ApplicationEventMulticaster（事件广播器）
            initApplicationEventMulticaster();

            // ⑨ 子类扩展点：Web 容器在这里创建内嵌 Tomcat
            onRefresh();

            // ⑩ 注册 ApplicationListener（监听器）
            registerListeners();

            // ⑪ ★ 实例化所有非懒加载的单例 Bean
            finishBeanFactoryInitialization(beanFactory);

            // ⑫ 完成刷新：清缓存、初始化 LifecycleProcessor、发布 ContextRefreshedEvent
            finishRefresh();
        } catch (BeansException ex) {
            destroyBeans();
            cancelRefresh(ex);
            throw ex;
        } finally {
            resetCommonCaches();
        }
    }
}
```

**必须记住的三个关键步骤**：

| 步骤 | 作用 | 典型实现 |
|---|---|---|
| **⑤ `invokeBeanFactoryPostProcessors`** | **解析配置类，注册 `BeanDefinition`** | `ConfigurationClassPostProcessor` |
| **⑥ `registerBeanPostProcessors`** | 注册 Bean 的后置处理器 | `AutowiredAnnotationBeanPostProcessor`、`CommonAnnotationBeanPostProcessor`、`AnnotationAwareAspectJAutoProxyCreator` |
| **⑪ `finishBeanFactoryInitialization`** | **创建所有单例 Bean** | `preInstantiateSingletons()` |

**为什么 ⑤ 在 ⑥ 之前**：`BeanFactoryPostProcessor` 可能**注册新的 `BeanPostProcessor`**（比如 `@Bean` 方法返回一个 `BeanPostProcessor`）。

### 2.3 `BeanDefinition`

**`BeanDefinition` 是「Bean 的图纸」**，容器按它来造 Bean。

```java
public interface BeanDefinition {
    String getBeanClassName();              // 类名
    String getScope();                      // singleton / prototype / request ...
    boolean isLazyInit();                   // 是否懒加载
    boolean isPrimary();                    // 是否首选
    String[] getDependsOn();                // 依赖的 Bean（保证初始化顺序）
    boolean isAutowireCandidate();          // 是否参与自动装配
    ConstructorArgumentValues getConstructorArgumentValues();   // 构造器参数
    MutablePropertyValues getPropertyValues();                  // 属性值
    String getInitMethodName();             // init-method
    String getDestroyMethodName();          // destroy-method
    int getRole();                          // ROLE_APPLICATION / ROLE_INFRASTRUCTURE
}
```

**`BeanDefinition` 从哪来**：

| 来源 | 处理者 |
|---|---|
| XML `<bean>` | `XmlBeanDefinitionReader` |
| `@Component` / `@Service` / `@Repository` / `@Controller` | `ClassPathBeanDefinitionScanner` |
| `@Bean` 方法 | `ConfigurationClassBeanDefinitionReader` |
| `@Import` | `ConfigurationClassParser` |
| 手动 `registerBeanDefinition()` | —— |

**关键**：**`@ComponentScan` 扫描发生在 `ConfigurationClassPostProcessor` 里**（步骤 ⑤），所以：

```java
@Component
public class Foo { }

// 如果 Foo 依赖一个 BeanFactoryPostProcessor 注册的 Bean，
// 那么 Foo 的 BeanDefinition 注册时，那个 Bean 还不存在
// 但没关系，因为 Bean 实例化（步骤 ⑪）在最后
```

### 2.4 Bean 生命周期的 13 个节点

```
① 实例化前：InstantiationAwareBeanPostProcessor.postProcessBeforeInstantiation
   └─ 返回非 null 则短路（不走后续流程，直接返回代理对象）

② 实例化：构造器（推断构造器 + 反射 newInstance）
   └─ 若无无参构造且有多个有参构造 → 抛 NoUniqueBeanDefinitionException

③ 实例化后：InstantiationAwareBeanPostProcessor.postProcessAfterInstantiation
   └─ 返回 false 则跳过属性填充

④ 属性填充（依赖注入）：populateBean
   ├─ InstantiationAwareBeanPostProcessor.postProcessProperties（@Autowired 在这里！）
   └─ applyPropertyValues（XML 的 <property>）

⑤ Aware 回调（按顺序）
   ├─ BeanNameAware.setBeanName
   ├─ BeanClassLoaderAware.setBeanClassLoader
   ├─ BeanFactoryAware.setBeanFactory
   ├─ EnvironmentAware.setEnvironment
   ├─ EmbeddedValueResolverAware
   ├─ ResourceLoaderAware
   ├─ ApplicationEventPublisherAware
   ├─ MessageSourceAware
   └─ ApplicationContextAware.setApplicationContext

⑥ 初始化前：BeanPostProcessor.postProcessBeforeInitialization
   └─ CommonAnnotationBeanPostProcessor 在这里执行 @PostConstruct

⑦ 初始化：
   ├─ InitializingBean.afterPropertiesSet()
   └─ init-method（@Bean(initMethod="xxx") 或 XML）

⑧ 初始化后：BeanPostProcessor.postProcessAfterInitialization
   └─ ★ AnnotationAwareAspectJAutoProxyCreator 在这里生成 AOP 代理

⑨ 注册销毁回调：DisposableBeanAdapter / @PreDestroy

⑩ 使用（放入 singletonObjects）

⑪ 销毁前：DestructionAwareBeanPostProcessor.postProcessBeforeDestruction
   └─ CommonAnnotationBeanPostProcessor 在这里执行 @PreDestroy

⑫ 销毁：
   ├─ DisposableBean.destroy()
   └─ destroy-method（@Bean(destroyMethod="xxx") 或 XML）

⑬ 销毁后：容器关闭
```

**顺序记忆**：

```
构造 → 属性注入 → Aware → @PostConstruct → afterPropertiesSet → init-method
     → [AOP 代理] → 使用 → @PreDestroy → destroy → destroy-method
```

**`@PostConstruct` 和 `afterPropertiesSet` 谁先**：**`@PostConstruct` 先**（它在 `postProcessBeforeInitialization` 里，早于 `afterPropertiesSet`）。

**验证代码**：

```java
@Component
public class LifecycleDemo implements BeanNameAware, BeanFactoryAware,
        ApplicationContextAware, InitializingBean, DisposableBean {

    public LifecycleDemo() { log("1. 构造器"); }

    @Autowired
    public void setDep(SomeDep dep) { log("2. 属性注入"); }

    @Override public void setBeanName(String name) { log("3. BeanNameAware"); }
    @Override public void setBeanFactory(BeanFactory bf) { log("4. BeanFactoryAware"); }
    @Override public void setApplicationContext(ApplicationContext ctx) { log("5. ApplicationContextAware"); }

    @PostConstruct
    public void postConstruct() { log("6. @PostConstruct"); }

    @Override public void afterPropertiesSet() { log("7. afterPropertiesSet"); }

    public void customInit() { log("8. init-method"); }

    @PreDestroy
    public void preDestroy() { log("9. @PreDestroy"); }

    @Override public void destroy() { log("10. destroy"); }

    public void customDestroy() { log("11. destroy-method"); }
}
```

### 2.5 `BeanFactoryPostProcessor` vs `BeanPostProcessor`

| | `BeanFactoryPostProcessor` | `BeanPostProcessor` |
|---|---|---|
| 作用对象 | **`BeanDefinition`（图纸）** | **Bean 实例（成品）** |
| 执行时机 | **`refresh()` 步骤 ⑤**（所有 Bean 实例化之前） | **每个 Bean 初始化前后**（步骤 ⑥ 注册，⑪ 执行） |
| 典型实现 | `ConfigurationClassPostProcessor`、`PropertySourcesPlaceholderConfigurer` | `AutowiredAnnotationBeanPostProcessor`、`AnnotationAwareAspectJAutoProxyCreator` |
| 能否 `@Autowired` | **不能**（此时其他 Bean 还没创建） | 能（但要小心，可能过早初始化） |
| 执行次数 | 每个 `BeanFactoryPostProcessor` **一次** | 每个 Bean **多次** |

**`BeanFactoryPostProcessor` 不能 `@Autowired` 的原因**：

它在「Bean 还没创建」的阶段执行，如果它依赖某个 Bean，会触发该 Bean 提前创建 → **破坏生命周期顺序**。

**解决**：

```java
@Component
public class MyBFPP implements BeanFactoryPostProcessor, BeanFactoryAware {
    private BeanFactory beanFactory;

    @Override
    public void setBeanFactory(BeanFactory bf) { this.beanFactory = bf; }

    @Override
    public void postProcessBeanFactory(ConfigurableListableBeanFactory bf) {
        // 需要时再 getBean（延迟）
        // MyService s = beanFactory.getBean(MyService.class);
    }
}
```

### 2.6 `@Configuration` 的 CGLIB 增强

```java
@Configuration
public class AppConfig {
    @Bean
    public A a() { return new A(b()); }   // 调用 b()

    @Bean
    public B b() { return new B(); }
}
```

**问题**：`a()` 里直接调 `b()`，如果 `AppConfig` 是普通对象，会 `new` 一个**新的 `B`**，而不是容器里的单例。

**Spring 的解法**：**`@Configuration` 类被 CGLIB 增强**，`b()` 被拦截，返回容器里的单例。

```java
// 增强后的等价逻辑
public class AppConfig$$EnhancerBySpringCGLIB extends AppConfig {
    @Override
    public B b() {
        BeanFactory factory = ...;
        return (B) factory.getBean("b");   // 从容器取，保证单例
    }
}
```

**`proxyBeanMethods`**：

```java
@Configuration(proxyBeanMethods = true)    // 默认，CGLIB 增强
@Configuration(proxyBeanMethods = false)   // 不增强（Lite 模式）
```

| | `proxyBeanMethods=true`（Full） | `proxyBeanMethods=false`（Lite） |
|---|---|---|
| 是否 CGLIB 代理 | ✅ | ❌ |
| `@Bean` 方法互调 | **返回单例** | **每次 new** |
| 启动速度 | 慢（生成代理类） | **快** |
| 典型使用 | 业务配置类 | **Spring Boot 自动配置类**（方法间不互调） |

**`@Component` 和 `@Configuration` 的区别**：

```java
@Component
public class Config1 {
    @Bean public A a() { return new A(b()); }   // ❌ 每次 new B
    @Bean public B b() { return new B(); }
}

@Configuration
public class Config2 {
    @Bean public A a() { return new A(b()); }   // ✅ 拿到单例 B
    @Bean public B b() { return new B(); }
}
```

**注意**：`@Component` 里的 `@Bean` 方法**仍会被容器管理**（注册成 Bean），只是**方法间直接调用不走容器**。

### 2.7 Bean 的作用域

| 作用域 | 说明 | 生命周期 |
|---|---|---|
| **`singleton`**（默认） | 每个容器一个实例 | 容器启动创建，容器关闭销毁 |
| **`prototype`** | 每次 `getBean` 新建 | **容器不管理销毁**（调用方负责） |
| `request` | 每个 HTTP 请求一个 | 请求开始创建，结束销毁 |
| `session` | 每个 Session 一个 | Session 创建/销毁 |
| `application` | 每个 `ServletContext` 一个 | 应用级 |
| `websocket` | 每个 WebSocket 会话一个 | 连接级 |

```java
@Component
@Scope("prototype")
public class PrototypeBean { }

// 或
@Bean
@Scope(value = WebApplicationContext.SCOPE_REQUEST, proxyMode = ScopedProxyMode.TARGET_CLASS)
public RequestScopedBean requestBean() { return new RequestScopedBean(); }
```

**`prototype` 注入 `singleton`**：没问题。

**`singleton` 注入 `prototype`**：**只会注入一次**（单例创建时就固定了）。

**解法**：

```java
// ① 用 ObjectProvider
@Autowired
private ObjectProvider<PrototypeBean> beanProvider;
public void use() { PrototypeBean b = beanProvider.getObject(); }   // 每次新的

// ② 用 @Lookup
@Lookup
protected PrototypeBean getPrototypeBean() { return null; }   // Spring 覆写

// ③ 用 scoped proxy（request/session 场景）
@Scope(value = "prototype", proxyMode = ScopedProxyMode.TARGET_CLASS)
```

### 2.8 单例 Bean 是线程安全的吗

**不是**。**单例 Bean 的实例变量被所有线程共享**。

```java
@Service
public class UnsafeService {
    private int count = 0;   // ❌ 共享可变状态

    public int increment() { return ++count; }
}
```

**无状态 Bean 是安全的**：

```java
@Service
public class SafeService {
    private final UserMapper userMapper;   // 无状态（Mapper 也是线程安全的代理）

    public User get(Long id) { return userMapper.selectById(id); }
}
```

**规范**：

- **Service / Controller / Repository 保持无状态**
- **不要有可变的成员变量**（`static` 更要避免）
- **需要状态时用 `ThreadLocal` 或方法局部变量**
- **`@Scope("prototype")` 只在确实需要时用**

**常见误用**：

```java
@Controller
public class UnsafeController {
    private User currentUser;   // ❌ 并发下串号

    @GetMapping("/me")
    public User me(@RequestHeader Long userId) {
        currentUser = userService.get(userId);
        return currentUser;
    }
}
```

### 2.9 `@Autowired` 的注入过程

```java
// AutowiredAnnotationBeanPostProcessor.postProcessProperties
public PropertyValues postProcessProperties(PropertyValues pvs, Object bean, String beanName) {
    InjectionMetadata metadata = findAutowiringMetadata(beanName, bean.getClass(), pvs);
    metadata.inject(bean, beanName, pvs);   // 反射注入
    return pvs;
}

// AutowiredFieldElement.inject
protected void inject(Object bean, String beanName, PropertyValues pvs) throws Throwable {
    Field field = (Field) this.member;
    Object value;
    DependencyDescriptor desc = new DependencyDescriptor(field, this.required);
    // ★ 核心：resolveDependency
    value = beanFactory.resolveDependency(desc, beanName, autowiredBeanNames, typeConverter);
    if (value != null) {
        ReflectionUtils.makeAccessible(field);
        field.set(bean, value);
    }
}
```

**`resolveDependency` 的关键逻辑**（`DefaultListableBeanFactory`）：

```
① 如果是 Optional / ObjectFactory / ObjectProvider / @Lazy → 特殊处理
② 如果是 集合类型（List / Map / Set / 数组）→ 找所有匹配的 Bean
③ 如果是 普通类型
   ├─ findAutowireCandidates(type)  → 找到所有候选 Bean
   ├─ 候选为 0：
   │    ├─ required=true → 抛 NoSuchBeanDefinitionException
   │    └─ required=false → 返回 null
   ├─ 候选为 1 → 直接用
   └─ 候选 > 1：
        ├─ 有 @Primary → 用它
        ├─ 有 @Priority → 用它
        ├─ 字段名与 Bean 名匹配 → 用它（byName 兜底）
        └─ 否则 → 抛 NoUniqueBeanDefinitionException
```

**关键**：**`@Autowired` 先按类型，多个时按 `@Primary` → `@Priority` → 字段名**。

### 2.10 `@Configuration` 的解析流程

```
ConfigurationClassPostProcessor.postProcessBeanDefinitionRegistry
   ↓
ConfigurationClassParser.parse(candidates)
   ├─ 解析 @PropertySource
   ├─ 解析 @ComponentScan → 扫描包 → 递归 parse 扫到的类
   ├─ 解析 @Import
   │    ├─ 普通类 → 注册为 BeanDefinition
   │    ├─ ImportSelector → 调用 selectImports() 拿到类名数组 → 递归 parse
   │    └─ ImportBeanDefinitionRegistrar → 调用 registerBeanDefinitions()
   ├─ 解析 @ImportResource（XML）
   └─ 解析 @Bean 方法 → 记录到 configurationClass.beanMethods
   ↓
ConfigurationClassBeanDefinitionReader.loadBeanDefinitions
   ├─ 为每个 @Bean 方法注册 BeanDefinition（beanName = 方法名）
   └─ 为 @Import 的类注册 BeanDefinition
```

**`@Import` 的三种用法**：

```java
// ① 直接导入普通类（注册为 Bean）
@Import(FooConfig.class)

// ② ImportSelector（动态选类）
public class MySelector implements ImportSelector {
    @Override
    public String[] selectImports(AnnotationMetadata metadata) {
        return new String[]{"com.example.A", "com.example.B"};
    }
}
@Import(MySelector.class)

// ③ ImportBeanDefinitionRegistrar（完全手动注册）
public class MyRegistrar implements ImportBeanDefinitionRegistrar {
    @Override
    public void registerBeanDefinitions(AnnotationMetadata metadata,
                                        BeanDefinitionRegistry registry) {
        BeanDefinition bd = BeanDefinitionBuilder
                .genericBeanDefinition(Foo.class)
                .addPropertyValue("name", "bar")
                .getBeanDefinition();
        registry.registerBeanDefinition("foo", bd);
    }
}
@Import(MyRegistrar.class)
```

**这就是 Spring Boot 自动配置的基础**（`@EnableAutoConfiguration` 用 `ImportSelector`）。

### 2.11 Bean 的销毁

```java
// 销毁顺序（与创建相反）
① @PreDestroy
② DisposableBean.destroy()
③ destroy-method
```

**单例 Bean 的销毁时机**：`context.close()`（或 `runtime.addShutdownHook`）。

**`prototype` Bean 不销毁**：容器只管创建，不管销毁。**内存泄漏风险**。

**`@PreDestroy` 不执行的情况**：

- `prototype` Bean
- `kill -9`
- `System.exit()` 前没调 `close()`

**修复**：

```java
// 注册 ShutdownHook
SpringApplication.run(App.class, args);   // Boot 自动注册

// 或手动
context.registerShutdownHook();
```

---

## 3. 正确用法

### 3.1 标准配置类

```java
@Configuration(proxyBeanMethods = false)   // 业务配置类建议 false（启动快）
@EnableConfigurationProperties(AppProperties.class)
public class AppConfig {

    @Bean
    @ConditionalOnMissingBean
    public RestTemplate restTemplate(RestTemplateBuilder builder) {
        return builder
                .setConnectTimeout(Duration.ofSeconds(3))
                .setReadTimeout(Duration.ofSeconds(10))
                .build();
    }

    @Bean(destroyMethod = "shutdown")
    public ExecutorService bizExecutor() {
        return new ThreadPoolExecutor(
                8, 32, 60L, TimeUnit.SECONDS,
                new LinkedBlockingQueue<>(1000),
                new ThreadFactoryBuilder().setNameFormat("biz-%d").build(),
                new ThreadPoolExecutor.CallerRunsPolicy());
    }
}
```

### 3.2 自定义 `BeanPostProcessor`

```java
@Component
public class TimingBeanPostProcessor implements BeanPostProcessor {

    @Override
    public Object postProcessBeforeInitialization(Object bean, String beanName) {
        return bean;
    }

    @Override
    public Object postProcessAfterInitialization(Object bean, String beanName) {
        if (bean.getClass().isAnnotationPresent(Timed.class)) {
            return Proxy.newProxyInstance(
                    bean.getClass().getClassLoader(),
                    bean.getClass().getInterfaces(),
                    (proxy, method, args) -> {
                        long start = System.nanoTime();
                        try {
                            return method.invoke(bean, args);
                        } finally {
                            log.info("{}.{} cost={}ms", beanName, method.getName(),
                                    (System.nanoTime() - start) / 1_000_000);
                        }
                    });
        }
        return bean;
    }
}
```

**注意**：**`BeanPostProcessor` 会在所有 Bean 创建前实例化**，所以它**不能依赖业务 Bean**（会提前初始化）。

### 3.3 自定义 `BeanFactoryPostProcessor`

```java
@Component
public class CustomBFPP implements BeanFactoryPostProcessor {
    @Override
    public void postProcessBeanFactory(ConfigurableListableBeanFactory bf) {
        // 修改某个 BeanDefinition
        BeanDefinition bd = bf.getBeanDefinition("myService");
        bd.setLazyInit(true);

        // 或用 BeanDefinitionRegistryPostProcessor 动态注册
    }
}
```

**`BeanDefinitionRegistryPostProcessor`**（更强，可注册新 BeanDefinition）：

```java
@Component
public class MyRegistryPostProcessor implements BeanDefinitionRegistryPostProcessor {
    @Override
    public void postProcessBeanDefinitionRegistry(BeanDefinitionRegistry registry) {
        registry.registerBeanDefinition("dynamicBean",
                BeanDefinitionBuilder.genericBeanDefinition(DynamicBean.class).getBeanDefinition());
    }

    @Override
    public void postProcessBeanFactory(ConfigurableListableBeanFactory bf) { }
}
```

### 3.4 优雅关闭

```java
@Configuration
public class ShutdownConfig {

    @Bean
    public ApplicationListener<ContextClosedEvent> shutdownListener(ExecutorService executor) {
        return event -> {
            executor.shutdown();
            try {
                if (!executor.awaitTermination(30, TimeUnit.SECONDS)) {
                    executor.shutdownNow();
                }
            } catch (InterruptedException e) {
                executor.shutdownNow();
                Thread.currentThread().interrupt();
            }
        };
    }
}
```

### 3.5 条件装配

```java
@Configuration
public class ConditionalConfig {

    @Bean
    @ConditionalOnProperty(name = "feature.new-algo", havingValue = "true")
    public Algorithm newAlgorithm() { return new NewAlgorithm(); }

    @Bean
    @ConditionalOnMissingBean(Algorithm.class)
    public Algorithm defaultAlgorithm() { return new DefaultAlgorithm(); }

    @Bean
    @ConditionalOnClass(name = "com.example.Optional")
    public OptionalFeature optionalFeature() { return new OptionalFeature(); }
}
```

**注意**：**`@ConditionalOnMissingBean` 的判断顺序依赖配置类的加载顺序**，所以**自己写的配置类要放在自动配置之后**（用 `@AutoConfigureAfter`）。

### 3.6 生产配置清单

```
□ 所有 @Configuration 是否显式写了 proxyBeanMethods
□ 是否有单例 Bean 持有可变成员变量（线程安全）
□ 是否有 @Bean 方法的 destroyMethod 遗漏（线程池、连接池）
□ 是否有循环依赖（启动日志会警告）
□ 是否配置了 spring.main.lazy-initialization（启动优化，但有坑）
□ 是否有 Bean 冲突（用 --debug 看 ConditionEvaluationReport）
□ 自定义 BeanPostProcessor 是否依赖业务 Bean（会导致提前初始化）
□ 是否注册了 shutdown hook（Boot 自动）
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Spring 2.0 | 引入 `@Component` / `@Autowired` |
| Spring 2.5 | 支持注解配置 |
| Spring 3.0 | Java Config（`@Configuration` / `@Bean`） |
| Spring 3.1 | `@Profile`、`Environment` |
| Spring 4.0 | `@Conditional`、泛型依赖注入 |
| Spring 4.3 | 单构造器可省略 `@Autowired` |
| Spring 5.0 | 支持 `@Nullable`、Kotlin |
| **Spring 6.0** | **`javax.*` → `jakarta.*`**；`@Configuration` 的 CGLIB 支持 `final` 方法（用 Objenesis） |
| **Spring 6.1** | `@Configuration` 支持 `proxyBeanMethods` 的优化；`BeanRegistrar` |

---

## 5. 对比与选型

### 5.1 三种注入方式

| | 构造器注入 | Setter 注入 | 字段注入 |
|---|---|---|---|
| 不可变性 | **✅ `final`** | ❌ | ❌ |
| 依赖非空 | **✅ 编译期保证** | ❌ | ❌ |
| 循环依赖 | **❌ 直接报错** | ✅ 能解决 | ✅ 能解决 |
| 可测试性 | **✅ 直接 new** | 中 | ❌ 需反射 |
| 代码量 | 多 | 中 | **少** |
| 推荐 | **✅ 首选** | 可选依赖 | ❌ 避免 |

**规范**：**构造器注入 + `final` 字段**（Lombok 的 `@RequiredArgsConstructor`）。

### 5.2 作用域选择

| 场景 | 作用域 |
|---|---|
| Service / Mapper / Controller | `singleton` |
| 有状态的工具（如 `StringBuilder` 包装） | `prototype` |
| 请求上下文（`UserContext`） | `request` |
| 用户偏好 | `session` |

### 5.3 `@Autowired` vs `@Resource`

| | `@Autowired` | `@Resource` |
|---|---|---|
| 来源 | Spring | **JSR-250** |
| 匹配方式 | **先类型，再名称** | **先名称，再类型** |
| `required` | ✅ | ❌ |
| 支持 `@Qualifier` | ✅ | ❌（用 `name`） |
| 适用 | **Spring 项目首选** | 需要按名称注入时 |

---

## 6. 常见坑

### 6.1 坑一：`new` 出来的对象不受 Spring 管理

```java
@Service
public class OrderService {
    private UserService userService = new UserServiceImpl();   // ❌ 不是 Bean
}
```

**现象**：`userService` 里的 `@Autowired` 全是 `null`，`@Transactional` 不生效。

**修复**：**注入，不要 `new`**。

### 6.2 坑二：`@Configuration` 里的 `@Bean` 方法被 `private`/`final`

```java
@Configuration
public class AppConfig {
    @Bean
    private Foo foo() { return new Foo(); }   // ⚠️ 能注册，但 CGLIB 无法增强
}
```

**后果**：方法间互调不走容器（每次 new）。

**修复**：**`@Bean` 方法用 `public`（或至少包可见）**。

### 6.3 坑三：`@Configuration` 类被 `final`

```java
@Configuration
public final class AppConfig { }   // ❌ CGLIB 无法继承
```

**修复**：去掉 `final`，或用 `proxyBeanMethods = false`。

### 6.4 坑四：`ObjectProvider` 忘用导致 `prototype` 变单例

见 2.7。

### 6.5 坑五：单例 Bean 有可变状态

见 2.8。**最常见的并发 bug 来源**。

### 6.6 坑六：`@PostConstruct` 里用 `@Value` 注入的字段

**现象**：能拿到（因为 `@Value` 在属性填充阶段已注入）。**但**如果 `@PostConstruct` 里需要调用其他 Bean 的方法，可能触发**提前初始化**。

**修复**：用 `ApplicationRunner` 或 `@EventListener(ApplicationReadyEvent.class)`。

### 6.7 坑七：`BeanPostProcessor` 依赖业务 Bean

```java
@Component
public class BadBPP implements BeanPostProcessor {
    @Autowired
    private UserService userService;   // ❌ 会导致 UserService 提前初始化
}
```

**现象**：启动日志 `Bean 'userService' of type [...] is not eligible for getting processed by all BeanPostProcessors`。

**原因**：`BeanPostProcessor` 在步骤 ⑥ 就要实例化，此时注入 `UserService` 会触发它提前创建，**早于其他 `BeanPostProcessor` 注册完成** → `UserService` 拿不到某些增强（如 AOP 代理）。

**修复**：**用 `ObjectProvider` 延迟获取**，或改用 `ApplicationListener`。

### 6.8 坑八：`@Bean` 方法返回 `null`

```java
@Bean
public Foo foo() {
    if (cond) return new Foo();
    return null;   // ❌ Spring 会注册一个 NullBean
}
```

**现象**：注入时报 `NoSuchBeanDefinitionException`（`NullBean` 不算）。

**修复**：用 `@ConditionalOnProperty` 控制是否注册。

### 6.9 坑九：循环依赖

见第 4 章。

### 6.10 坑十：`@Scope("prototype")` 的 Bean 有 `@PreDestroy`

**现象**：`@PreDestroy` 不执行。

**原因**：**容器不管理 `prototype` 的销毁**。

**修复**：调用方负责清理，或用 `DisposableBean` 手动调用。

### 6.11 坑十一：`lazy-initialization=true` 掩盖了启动错误

```yaml
spring:
  main:
    lazy-initialization: true
```

**现象**：启动变快，但**第一次请求时才报 Bean 创建失败**。

**建议**：**只在开发环境用**；生产环境启动慢是正常的（要预热）。

### 6.12 坑十二：`@ComponentScan` 扫到了不该扫的包

```java
@SpringBootApplication(scanBasePackages = "com")   // ❌ 扫了整个 com 包
```

**后果**：把测试类、示例类、第三方包里的 `@Component` 都注册了。

**修复**：**默认扫启动类所在包及子包**，不要扩大。

### 6.13 坑十三：Bean 名冲突

```java
@Service("userService")
public class UserServiceImpl implements UserService { }

@Service("userService")   // ❌ 同名
public class OtherUserServiceImpl implements UserService { }
```

**现象**：后者覆盖前者（Boot 2.1+ 默认禁止覆盖，抛 `BeanDefinitionOverrideException`）。

**修复**：改名，或 `spring.main.allow-bean-definition-overriding=true`（**不推荐**）。

### 6.14 坑十四：`@Value` 拿不到值

```java
@Value("${app.name}")   // ❌ 配置里没有
private String name;
```

**现象**：启动失败 `Could not resolve placeholder`。

**修复**：给默认值 `@Value("${app.name:default}")`，或检查 `application.yml` 的 profile。

### 6.15 坑十五：`@ConfigurationProperties` 没生效

**原因**：

- 没加 `@EnableConfigurationProperties` 或 `@ConfigurationPropertiesScan`
- 没加 `@Component`（如果不用 `@EnableConfigurationProperties`）
- 字段没有 setter（**Spring Boot 2.x 需要 setter**，3.x 支持构造器绑定）

**修复**：

```java
@ConfigurationProperties(prefix = "app")
@Validated
public record AppProperties(
        @NotBlank String name,
        @Min(1) int timeout) { }

@SpringBootApplication
@ConfigurationPropertiesScan   // 扫描 @ConfigurationProperties
public class App { }
```

---

## 7. 自测

### 概念问

1. `BeanFactory` 和 `ApplicationContext` 的区别？
2. `refresh()` 的 12 步中，哪三步最关键？
3. Bean 生命周期的 13 个节点，`@PostConstruct` 在哪一步？

### 对比问

4. `BeanFactoryPostProcessor` 和 `BeanPostProcessor` 的区别？
5. `@Configuration` 和 `@Component` 的区别？
6. 构造器注入 / Setter 注入 / 字段注入的取舍？

### 场景问

7. 「`@Autowired` 注入的字段是 `null`」——可能的原因？
8. 「单例 Bean 并发下数据串号」——原因和修复？
9. 「`prototype` Bean 注入到单例里，每次都一样」——为什么？

### 参考答案要点

1. `BeanFactory` 是 IoC 最小内核（懒加载、需手动注册后置处理器）；`ApplicationContext` 是完整上下文（预实例化、自动注册后置处理器、国际化、事件、资源）。`ApplicationContext` 内部持有一个 `DefaultListableBeanFactory`。
2. ⑤ `invokeBeanFactoryPostProcessors`（解析配置类、注册 `BeanDefinition`）；⑥ `registerBeanPostProcessors`（注册后置处理器）；⑪ `finishBeanFactoryInitialization`（创建所有单例）。
3. 第 ⑥ 步（`postProcessBeforeInitialization`），由 `CommonAnnotationBeanPostProcessor` 执行，**早于 `afterPropertiesSet`**。
4. `BeanFactoryPostProcessor` 作用于 `BeanDefinition`（图纸），在所有 Bean 实例化前执行一次；`BeanPostProcessor` 作用于 Bean 实例，在每个 Bean 初始化前后执行。
5. `@Configuration` 默认被 CGLIB 增强（`proxyBeanMethods=true`），`@Bean` 方法互调返回容器单例；`@Component` 不增强，互调会 `new` 新对象。
6. **构造器注入**（`final` + 非空 + 易测试）首选；Setter 用于可选依赖；字段注入简洁但不可变性和可测试性差，且掩盖循环依赖。
7. ① 对象是 `new` 出来的（不受 Spring 管理）；② 类没加 `@Component`/`@Service`；③ `@ComponentScan` 没扫到；④ 是 `static` 字段；⑤ 在 `@PostConstruct` 之前就用；⑥ 是 `BeanPostProcessor` 且被提前创建。
8. 单例 Bean 持有可变成员变量。修复：改为无状态（方法局部变量 / `ThreadLocal` / 参数传递），或用 `prototype`。
9. 单例 Bean 只在创建时注入一次。修复：`ObjectProvider` / `@Lookup` / `ScopedProxyMode.TARGET_CLASS`。

---

## 8. 延伸阅读

- 上一章：Tomcat 架构与请求处理
- 下一章：依赖注入与循环依赖
- Spring 官方文档「The IoC Container」
- 《Spring 揭秘》第 2、3 章
- [专题 A 第 6 章：反射、注解、动态代理与 SPI](../专题A-工程化与语言进阶/06-反射与注解.md)
- 第 6 卷第 1 章：类加载

---

**下一章** → [第 4 章 · 依赖注入与循环依赖](04-依赖注入与循环依赖.md)