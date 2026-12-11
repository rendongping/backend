# 第 5 章 · AOP 原理与代理

> **一句话结论**：**AOP = 动态代理 + 方法拦截器链**。Spring 在 `BeanPostProcessor.postProcessAfterInitialization` 里用 `AbstractAutoProxyCreator` 把原始 Bean 换成代理对象。
> **JDK 代理基于接口（`Proxy` + `InvocationHandler`），CGLIB 基于继承（`Enhancer` + `MethodInterceptor`）**。Spring Boot 2.x 起**默认强制 CGLIB**（`proxyTargetClass=true`）。
> **AOP 失效的根因只有一条：调用没经过代理对象**。同类 `this.b()`、`private`/`final`/`static` 方法、`new` 出来的对象，都是这个问题。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 反射 `Method.invoke` | [专题 A 第 6 章](../专题A-工程化与语言进阶/06-反射与注解.md) |
| 2. Bean 生命周期（第 ⑧ 步生成代理） | 本卷第 3 章 |
| 3. 字节码生成（了解即可） | —— |
| 4. `@Transactional` 失效场景 | 第 8 卷第 8 章 |

---

## 1. 它解决什么问题

### 1.1 横切关注点

```java
// 没有 AOP
public void createOrder(CreateOrderCmd cmd) {
    long start = System.currentTimeMillis();          // ① 监控
    log.info("createOrder start, cmd={}", cmd);       // ② 日志
    TransactionStatus tx = tm.getTransaction(def);    // ③ 事务
    try {
        // ★ 真正的业务（只有 3 行）
        Order order = buildOrder(cmd);
        orderMapper.insert(order);
        stockMapper.deduct(cmd.getSkuId(), cmd.getQuantity());

        tx.commit();                                   // ③ 事务
        return order.getId();
    } catch (Exception e) {
        tx.rollback();                                 // ③ 事务
        throw e;
    } finally {
        log.info("createOrder end, cost={}ms", System.currentTimeMillis() - start);  // ② 日志
        metrics.record("createOrder", System.currentTimeMillis() - start);           // ① 监控
    }
}
```

**问题**：

| 问题 | 说明 |
|---|---|
| **代码膨胀** | 每个方法都套一遍 |
| **职责混乱** | 业务代码被横切逻辑淹没 |
| **容易漏** | 新方法忘了加日志/监控 |
| **难维护** | 改监控方式要改所有方法 |

**AOP 的价值**：**把横切逻辑从业务代码里抽出来，用「切点」声明式地织入**。

### 1.2 AOP 的核心概念

| 概念 | 含义 | Spring 对应 |
|---|---|---|
| **`JoinPoint`（连接点）** | 程序执行的可插入点 | **方法调用**（Spring 只支持方法级） |
| **`Pointcut`（切点）** | 匹配连接点的表达式 | `@Pointcut("execution(* com.x.service.*.*(..))")` |
| **`Advice`（通知）** | 在连接点执行的动作 | `@Before` / `@After` / `@Around` 等 |
| **`Aspect`（切面）** | Pointcut + Advice 的模块 | `@Aspect` 类 |
| **`Weaving`（织入）** | 把切面应用到目标对象 | **运行时（动态代理）** |
| **`Target`（目标）** | 被代理的对象 | 原始 Bean |
| **`Proxy`（代理）** | 增强后的对象 | CGLIB / JDK 代理 |
| **`Introduction`（引入）** | 给目标添加新方法/字段 | `@DeclareParents` |

**Spring AOP vs AspectJ**：

| | Spring AOP | AspectJ |
|---|---|---|
| 织入时机 | **运行时（动态代理）** | 编译期 / 类加载期（字节码增强） |
| 连接点 | **仅方法** | 方法、字段、构造器、`static` 块 |
| 性能 | 有代理开销（一次方法调用） | **无（直接改字节码）** |
| 依赖 | 无需额外工具 | 需 `ajc` 编译器或 `javaagent` |
| 支持 `self-invocation` | ❌ | ✅ |
| 使用 | **绝大多数场景** | 极致性能 / 非方法连接点 |

---

## 2. 核心原理

### 2.1 两种动态代理

#### JDK 动态代理

```java
public interface UserService {
    void save(User user);
}

// 代理工厂
public class JdkProxyFactory {
    public static <T> T create(Class<T> iface, T target) {
        return (T) Proxy.newProxyInstance(
                iface.getClassLoader(),
                new Class<?>[]{ iface },
                new InvocationHandler() {
                    @Override
                    public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
                        System.out.println("before: " + method.getName());
                        try {
                            return method.invoke(target, args);
                        } finally {
                            System.out.println("after: " + method.getName());
                        }
                    }
                });
    }
}
```

**生成的代理类**（反编译 `$Proxy0`）：

```java
public final class $Proxy0 extends Proxy implements UserService {
    private static Method m3;   // save

    public final void save(User user) {
        try {
            this.h.invoke(this, m3, new Object[]{user});   // ★ 转到 InvocationHandler
        } catch (RuntimeException | Error e) {
            throw e;
        } catch (Throwable e) {
            throw new UndeclaredThrowableException(e);
        }
    }
}
```

**限制**：

- **只能代理接口**（`Proxy.newProxyInstance` 的第二个参数是接口数组）
- **代理类继承 `Proxy`**，所以无法代理 `final` 类（`Proxy` 不是 `final`，但接口实现类可以是 `final`）
- **无法代理 `final` 方法**（接口里没有 `final` 方法，所以没问题）
- **性能**：基于反射调用，JDK 8+ 有 `MethodHandle` 优化，接近直接调用

#### CGLIB 动态代理

```java
public class CglibProxyFactory {
    public static <T> T create(Class<T> targetClass) {
        Enhancer enhancer = new Enhancer();
        enhancer.setSuperclass(targetClass);   // ★ 继承目标类
        enhancer.setCallback((MethodInterceptor) (obj, method, args, proxy) -> {
            System.out.println("before: " + method.getName());
            try {
                return proxy.invokeSuper(obj, args);   // 调用父类（原始）方法
            } finally {
                System.out.println("after: " + method.getName());
            }
        });
        return (T) enhancer.create();
    }
}
```

**生成的代理类**：

```java
public class UserServiceImpl$$EnhancerByCGLIB$$xxx extends UserServiceImpl {
    private MethodInterceptor CGLIB$CALLBACK_0;

    @Override
    public final void save(User user) {   // ★ 注意是 final！
        MethodInterceptor mi = this.CGLIB$CALLBACK_0;
        if (mi == null) {
            super.save(user);
        } else {
            mi.intercept(this, CGLIB$save$0$Method, new Object[]{user}, CGLIB$save$0$Proxy);
        }
    }
}
```

**限制**：

- **无法代理 `final` 类**（无法继承）
- **无法代理 `final` 方法**（无法覆写）
- **无法代理 `private` 方法**（子类不可见）
- **无法代理 `static` 方法**（不属于实例）
- **构造器会被调用两次**（一次创建代理，一次创建目标；Spring 用 `Objenesis` 绕过，不调构造器）

#### 对比

| | JDK 代理 | CGLIB |
|---|---|---|
| 前提 | **目标类实现接口** | 目标类**非 `final`** |
| 原理 | 实现相同接口 | **继承目标类** |
| 代理类 | 实现接口 + 继承 `Proxy` | 继承目标类 |
| 方法范围 | **接口方法** | 所有可覆写方法 |
| 性能（创建） | **快** | 慢（生成字节码） |
| 性能（调用） | 中（反射） | **快**（直接调用） |
| 依赖 | JDK 自带 | Spring 内置（`spring-core` 重打包了 CGLIB） |
| 坑 | 只能看到接口方法 | `final` / `private` 无法代理 |

### 2.2 Spring 怎么选代理

```java
// DefaultAopProxyFactory.createAopProxy
public AopProxy createAopProxy(AdvisedSupport config) {
    if (config.isOptimize() || config.isProxyTargetClass() || hasNoUserSuppliedProxyInterfaces(config)) {
        Class<?> targetClass = config.getTargetClass();
        if (targetClass == null) {
            throw new AopConfigException("TargetSource cannot determine target class...");
        }
        if (targetClass.isInterface() || Proxy.isProxyClass(targetClass)) {
            return new JdkDynamicAopProxy(config);
        }
        return new ObjenesisCglibAopProxy(config);   // ★ CGLIB
    } else {
        return new JdkDynamicAopProxy(config);       // ★ JDK
    }
}
```

**决策逻辑**：

```
proxyTargetClass = true ?
   ├── 是 → 目标是接口？→ JDK 代理（因为接口无法继承）
   │                → 否则 → CGLIB
   └── 否 → 有接口？
             ├── 是 → JDK 代理
             └── 否 → CGLIB
```

**Spring Boot 的默认**：

```yaml
spring:
  aop:
    proxy-target-class: true    # Boot 2.x+ 默认 true
```

**为什么 Boot 默认 CGLIB**：

- **不需要接口**（更灵活）
- **能代理所有方法**（不只是接口方法）
- **性能略好**（调用时）
- **坑**：`@Autowired` 时按接口类型注入仍可用（CGLIB 代理也实现接口）

**注意**：**`proxyTargetClass=true` 会导致注入时按实现类类型也能匹配**，但也可能引发 `BeanNotOfRequiredTypeException`（当按实现类注入且代理是 JDK 代理时）。

### 2.3 AOP 代理的创建时机

```java
// AbstractAutoProxyCreator（BeanPostProcessor）
@Override
public Object postProcessAfterInitialization(Object bean, String beanName) {
    if (bean != null) {
        Object cacheKey = getCacheKey(bean.getClass(), beanName);
        if (this.earlyProxyReferences.remove(cacheKey) != bean) {
            return wrapIfNecessary(bean, beanName, cacheKey);   // ★ 在这里生成代理
        }
    }
    return bean;
}

protected Object wrapIfNecessary(Object bean, String beanName, Object cacheKey) {
    // ① 已经代理过 → 跳过
    if (StringUtils.hasLength(beanName) && this.targetSourcedBeans.contains(beanName)) {
        return bean;
    }
    if (Boolean.FALSE.equals(this.advisedBeans.get(cacheKey))) {
        return bean;
    }

    // ② 基础设施类（Advice / Pointcut / Advisor）→ 跳过
    if (isInfrastructureClass(bean.getClass()) || shouldSkip(bean.getClass(), beanName)) {
        this.advisedBeans.put(cacheKey, Boolean.FALSE);
        return bean;
    }

    // ③ ★ 找到匹配的 Advisor（切面）
    Object[] specificInterceptors = getAdvicesAndAdvisorsForBean(bean.getClass(), beanName, null);
    if (specificInterceptors != DO_NOT_PROXY) {
        this.advisedBeans.put(cacheKey, Boolean.TRUE);

        // ④ 创建代理
        Object proxy = createProxy(bean.getClass(), beanName, specificInterceptors, new SingletonTargetSource(bean));
        this.proxyTypes.put(cacheKey, proxy.getClass());
        return proxy;
    }

    this.advisedBeans.put(cacheKey, Boolean.FALSE);
    return bean;
}
```

**关键**：

- **在 `postProcessAfterInitialization`**（初始化之后，`@PostConstruct` 之后）
- **只对匹配到切点的 Bean 生成代理**
- **`@PostConstruct` 里 `this` 是原始对象**

### 2.4 `Advisor` / `Advice` / `Pointcut` 的关系

```
Advisor = Pointcut + Advice
   │
   ├── Pointcut：什么时候拦截（正则/AspectJ 表达式）
   └── Advice：拦截后做什么（Before/After/Around...）
```

**Spring 内部的 `Advisor` 体系**：

| 类 | 作用 |
|---|---|
| `PointcutAdvisor` | 带 `Pointcut` 的 `Advisor` |
| `InstantiationModelAwarePointcutAdvisor` | `@Aspect` 解析后的 `Advisor` |
| `DefaultPointcutAdvisor` | 通用实现 |
| `AspectJPointcutAdvisor` | AspectJ 表达式 |
| `IntroductionAdvisor` | 引入（`@DeclareParents`） |

**`@Aspect` 的解析**：

```
@Aspect 类
   ↓ AspectJExpressionPointcut + Advice
每个 @Before / @After / @Around 方法 → 一个 Advisor
   ↓
注册到 BeanFactory 的 advisor 列表
   ↓
AbstractAutoProxyCreator 为每个 Bean 匹配 Advisor
```

### 2.5 拦截器链的执行

**代理对象的方法调用**：

```java
// JdkDynamicAopProxy.invoke
public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
    MethodInvocation invocation = new ReflectiveMethodInvocation(proxy, target, method, args, targetClass, chain);
    // ★ 执行拦截器链
    return invocation.proceed();
}

// ReflectiveMethodInvocation.proceed
public Object proceed() throws Throwable {
    // ① 所有拦截器执行完 → 调用目标方法
    if (this.currentInterceptorIndex == this.interceptorsAndDynamicMethodMatchers.size() - 1) {
        return invokeJoinpoint();
    }

    // ② 取下一个拦截器
    Object interceptorOrInterceptionAdvice =
            this.interceptorsAndDynamicMethodMatchers.get(++this.currentInterceptorIndex);

    // ③ 执行
    if (interceptorOrInterceptionAdvice instanceof InterceptorAndDynamicMethodMatcher) {
        // 运行时匹配
    } else {
        return ((MethodInterceptor) interceptorOrInterceptionAdvice).invoke(this);
    }
}
```

**拦截器链是「递归 + 索引递增」**：

```
proceed()
  ├─ index=0 → BeforeAdvice.invoke(this) → 内部调用 this.proceed()
  │     ├─ index=1 → AfterAdvice.invoke(this) → 内部调用 this.proceed()
  │     │     ├─ index=2 → AroundAdvice.invoke(this)
  │     │     │     ├─ index=3 → 目标方法
  │     │     │     └─ 返回
  │     │     └─ 返回（After）
  │     └─ 返回（Before）
  └─ 返回
```

**关键**：**链的顺序由 `@Order` / `Ordered` 决定**。

### 2.6 五种通知的执行顺序

```java
@Aspect
@Component
@Order(1)
public class LogAspect {

    @Around("execution(* com.example.service.*.*(..))")
    public Object around(ProceedingJoinPoint pjp) throws Throwable {
        System.out.println("Around-Before");
        try {
            Object result = pjp.proceed();
            System.out.println("Around-After-Returning");
            return result;
        } catch (Throwable t) {
            System.out.println("Around-After-Throwing");
            throw t;
        } finally {
            System.out.println("Around-After-Finally");
        }
    }

    @Before("execution(* com.example.service.*.*(..))")
    public void before() { System.out.println("Before"); }

    @AfterReturning(pointcut = "...", returning = "result")
    public void afterReturning(Object result) { System.out.println("AfterReturning"); }

    @AfterThrowing(pointcut = "...", throwing = "e")
    public void afterThrowing(Throwable e) { System.out.println("AfterThrowing"); }

    @After("...")
    public void after() { System.out.println("After"); }
}
```

**正常返回**：

```
Around-Before
Before
<目标方法>
AfterReturning
After
Around-After-Returning
Around-After-Finally
```

**抛异常**：

```
Around-Before
Before
<目标方法抛异常>
AfterThrowing
After
Around-After-Throwing
Around-After-Finally
```

**记忆**：

```
Around-Before → Before → [方法] → AfterReturning/AfterThrowing → After → Around-After
```

**为什么 `After` 在 `Around-After` 之前**：`After` 本质是 `finally`，在 `Around` 的 `proceed()` 内部执行完。

**一个 Aspect 内部**：`@Around` **包住其他所有通知**（因为它是「最外层」的拦截器）。

### 2.7 多个切面的顺序

```java
@Aspect @Order(1) @Component class A { }   // 先执行
@Aspect @Order(2) @Component class B { }   // 后执行
```

**执行顺序**：

```
A.before → B.before → [方法] → B.after → A.after
```

**即：`@Order` 小的在外层（像洋葱）**。

**`@Order` 的取值**：

| 值 | 含义 |
|---|---|
| `Ordered.HIGHEST_PRECEDENCE` | `Integer.MIN_VALUE`（最外层） |
| 小正数 | 靠外 |
| `Ordered.LOWEST_PRECEDENCE` | `Integer.MAX_VALUE`（最内层） |
| 不写 | `LOWEST_PRECEDENCE` |

**Spring 内置切面的 Order**：

| 切面 | Order |
|---|---|
| `ExposeInvocationInterceptor` | `HIGHEST_PRECEDENCE + 1` |
| **`AsyncAnnotationBeanPostProcessor`** | `LOWEST_PRECEDENCE`（很内层） |
| **`TransactionInterceptor`** | `LOWEST_PRECEDENCE` |
| `SecurityInterceptor` | `-100`（较外层） |

**注意**：**`@Transactional` 和 `@Async` 都是 `LOWEST_PRECEDENCE`**，同时用时的顺序**不确定**（这是第 8 卷第 8 章 2.10 ⑩ 的坑）。

### 2.8 切点表达式

```java
// execution：最常用
execution(modifiers? return-type declaring-type?method-name(param) throws?)

// 示例
execution(public * *(..))                        // 所有 public 方法
execution(* com.example.service.*.*(..))         // service 包下所有方法
execution(* com.example..*.*(..))                // service 及子包（..）
execution(* com.example.service.UserService.*(..))  // 指定类
execution(* save*(..))                           // 方法名以 save 开头
execution(* *(String, ..))                       // 第一个参数是 String
execution(* *(..) throws java.io.IOException)    // 抛 IOException

// 注解切点
@annotation(org.springframework.transaction.annotation.Transactional)
@within(org.springframework.stereotype.Service)
@target(...)
@args(...)

// 组合
execution(* com.example..*.*(..))
    && @annotation(com.example.Log)
    && !@annotation(com.example.NoLog)
```

**`within` vs `target` vs `this`**：

| 表达式 | 含义 |
|---|---|
| `within(Type)` | **目标类**（声明类型）匹配 |
| `target(Type)` | **目标对象** `instanceof Type` |
| `this(Type)` | **代理对象** `instanceof Type` |

**`execution` vs `@annotation`**：

| | `execution` | `@annotation` |
|---|---|---|
| 匹配依据 | 方法签名 | 方法注解 |
| 性能 | 快（编译期可优化） | 需反射读注解 |
| 灵活 | 中 | **高** |

**推荐**：**自定义注解 + `@annotation`**（精确控制，不误伤）。

```java
@Target(ElementType.METHOD)
@Retention(RetentionPolicy.RUNTIME)
public @interface DistributedLock {
    String key() default "";
    long timeout() default 3000;
}

@Aspect
@Component
public class DistributedLockAspect {
    @Around("@annotation(lock)")
    public Object around(ProceedingJoinPoint pjp, DistributedLock lock) throws Throwable {
        String key = SpelUtil.parse(lock.key(), pjp.getArgs());
        try (LockHandle h = lockService.tryLock(key, lock.timeout())) {
            return pjp.proceed();
        }
    }
}
```

### 2.9 AOP 失效的场景（全清单）

#### ① 同类内部调用（最常见）

```java
@Service
public class OrderService {
    public void a() {
        this.b();    // ❌ this 是原始对象
    }

    @Transactional
    public void b() { }
}
```

**原因**：`this` 指向被代理对象内部的原始实例，不走代理。

**修复**：

```java
// 方案 1：注入自身
@Autowired @Lazy
private OrderService self;
public void a() { self.b(); }

// 方案 2：AopContext（需 exposeProxy）
@EnableAspectJAutoProxy(exposeProxy = true)
public void a() { ((OrderService) AopContext.currentProxy()).b(); }

// 方案 3：拆到不同类（推荐）
```

#### ② 方法非 `public`

```java
@Transactional
private void b() { }   // ❌ CGLIB 无法覆写 private
```

**Spring 6 的变化**：支持 `protected` / 包可见（因为 `MethodValidation` 改进），但 **`private` 仍不支持**。

#### ③ `final` / `static` 方法

```java
@Transactional
public final void b() { }   // ❌ CGLIB 无法覆写 final
```

#### ④ 类被 `final`

```java
@Service
public final class OrderService { }   // ❌ 无法继承
```

#### ⑤ 对象不是 Spring 管理的

```java
OrderService s = new OrderServiceImpl();   // ❌ 没有代理
```

#### ⑥ 注解不在代理能看到的层级

```java
public interface OrderService {
    @Transactional   // ⚠️ 接口上的注解，CGLIB 代理时可能读不到
    void create();
}
```

**原因**：`@Transactional` 的 `TransactionAttributeSource` 默认会查接口方法，但如果 `proxyTargetClass=true` 且实现类方法上没注解，行为取决于 `AnnotationTransactionAttributeSource` 的配置。

**规范**：**注解写在实现类方法上**。

#### ⑦ `@Async` + `@Transactional` 顺序问题

见 2.7。两者都是 `LOWEST_PRECEDENCE`，顺序不确定。

#### ⑧ 切面本身没被 Spring 管理

```java
@Aspect
public class LogAspect { }   // ❌ 没有 @Component
```

#### ⑨ 切点表达式写错

```java
@Around("execution(* com.example.service.*.*(..))")   // 只匹配 service 包，不含子包
@Around("execution(* com.example.service..*.*(..))")  // ✅ 含子包
```

#### ⑩ 被其他切面吞掉异常

```java
@Around("...")
public Object around(ProceedingJoinPoint pjp) {
    try {
        return pjp.proceed();
    } catch (Exception e) {
        return null;   // ❌ 吞掉，事务切面收不到异常
    }
}
```

**修复**：`@Order` 让事务切面在外层，或重新抛出。

#### ⑪ `@PostConstruct` 中调用

**原因**：`@PostConstruct` 在 `postProcessBeforeInitialization` 执行，**代理在 `postProcessAfterInitialization` 才生成**。

#### ⑫ 使用 `AopContext` 但没开 `exposeProxy`

```java
AopContext.currentProxy()   // ❌ IllegalStateException: Cannot find current proxy
```

**修复**：`@EnableAspectJAutoProxy(exposeProxy = true)`。

#### ⑬ `prototype` Bean 的 `@Async` 等

一般没问题，但要注意作用域代理。

#### ⑭ `@Around` 返回 `null` 但方法需要返回值

```java
@Around("...")
public Object around(ProceedingJoinPoint pjp) {
    pjp.proceed();
    return null;   // ❌ 调用方收到 null
}
```

#### ⑮ `@Around` 没调用 `proceed()`

```java
@Around("...")
public Object around(ProceedingJoinPoint pjp) {
    return "cached";   // 目标方法根本没执行
}
```

**这有时是故意的**（缓存、降级），但要注意副作用。

### 2.10 代理对象与原始对象

```java
@Service
public class OrderService {
    public void test() {
        System.out.println(this.getClass().getName());
        // com.example.OrderService$$EnhancerBySpringCGLIB$$abc123
    }
}
```

**关键事实**：

| 事实 | 说明 |
|---|---|
| **代理对象不是原始对象** | `proxy.getClass() != target.getClass()` |
| **代理对象持有原始对象引用** | `SingletonTargetSource.target` |
| **`this` 在方法内是原始对象** | 所以同类调用失效 |
| **`AopUtils.getTargetClass(proxy)`** | 拿原始类 |
| **`AopProxyUtils.getSingletonTarget(proxy)`** | 拿原始对象 |
| **`AopTestUtils.getTargetObject(proxy)`** | 同上（测试用） |

**判断是否代理**：

```java
AopUtils.isAopProxy(bean)        // 是否代理
AopUtils.isJdkDynamicProxy(bean) // 是否 JDK 代理
AopUtils.isCglibProxy(bean)      // 是否 CGLIB 代理
```

### 2.11 `exposeProxy` 与 `AopContext`

```java
@Configuration
@EnableAspectJAutoProxy(exposeProxy = true)
public class AopConfig { }
```

**原理**：`ExposeInvocationInterceptor` 把当前 `MethodInvocation` 放入 `ThreadLocal`（`AopContext`）。

```java
public class AopContext {
    private static final ThreadLocal<Object> currentProxy = new NamedThreadLocal<>("Current AOP proxy");

    public static Object currentProxy() {
        Object proxy = currentProxy.get();
        if (proxy == null) {
            throw new IllegalStateException("Cannot find current proxy: ...");
        }
        return proxy;
    }
}
```

**坑**：

- **默认关闭**（有性能开销）
- **异步线程里丢失**（`ThreadLocal`）

---

## 3. 正确用法

### 3.1 标准切面

```java
@Aspect
@Component
@Order(Ordered.LOWEST_PRECEDENCE - 100)
@RequiredArgsConstructor
public class OperationLogAspect {

    private final OperationLogService logService;

    @Pointcut("@annotation(com.example.annotation.OperationLog)")
    public void pointcut() { }

    @Around("pointcut() && @annotation(anno)")
    public Object around(ProceedingJoinPoint pjp, OperationLog anno) throws Throwable {
        long start = System.currentTimeMillis();
        Object result = null;
        Throwable error = null;
        try {
            result = pjp.proceed();
            return result;
        } catch (Throwable t) {
            error = t;
            throw t;
        } finally {
            try {
                // 异步写日志，不影响主流程
                logService.asyncSave(buildLog(pjp, anno, result, error,
                        System.currentTimeMillis() - start));
            } catch (Exception e) {
                log.error("记录操作日志失败", e);
            }
        }
    }

    private OperationLogDO buildLog(ProceedingJoinPoint pjp, OperationLog anno,
                                     Object result, Throwable error, long cost) {
        MethodSignature sig = (MethodSignature) pjp.getSignature();
        OperationLogDO log = new OperationLogDO();
        log.setModule(anno.module());
        log.setAction(anno.action());
        log.setMethod(sig.getDeclaringTypeName() + "#" + sig.getName());
        log.setArgs(JsonUtil.toJson(pjp.getArgs()));
        log.setCost(cost);
        log.setSuccess(error == null);
        log.setErrorMsg(error == null ? null : error.getMessage());
        return log;
    }
}
```

### 3.2 自定义注解 + 切面

```java
@Target(ElementType.METHOD)
@Retention(RetentionPolicy.RUNTIME)
@Documented
public @interface RateLimit {
    String key();
    int limit() default 10;
    int window() default 1;
}

@Aspect
@Component
@RequiredArgsConstructor
public class RateLimitAspect {

    private final RedisTemplate<String, String> redis;

    @Around("@annotation(rateLimit)")
    public Object around(ProceedingJoinPoint pjp, RateLimit rateLimit) throws Throwable {
        String key = "rl:" + SpelUtil.parse(rateLimit.key(), pjp);
        Long count = redis.opsForValue().increment(key);
        if (count == 1) {
            redis.expire(key, Duration.ofSeconds(rateLimit.window()));
        }
        if (count > rateLimit.limit()) {
            throw new BizException("请求过于频繁");
        }
        return pjp.proceed();
    }
}
```

### 3.3 注解合并（`@AliasFor`）

```java
@Target(ElementType.METHOD)
@Retention(RetentionPolicy.RUNTIME)
@Transactional(rollbackFor = Exception.class)   // ❌ 不能直接组合，注解不支持继承
public @interface BizTransactional { }
```

**正确做法**：

```java
@Target(ElementType.METHOD)
@Retention(RetentionPolicy.RUNTIME)
@Transactional(rollbackFor = Exception.class)
public @interface BizTransactional {
    @AliasFor(annotation = Transactional.class, attribute = "propagation")
    Propagation propagation() default Propagation.REQUIRED;

    @AliasFor(annotation = Transactional.class, attribute = "timeout")
    int timeout() default 30;
}
```

**注意**：**`@AliasFor` 只能用于「元注解」的属性覆盖**，Spring 的 `AnnotationUtils.synthesizeAnnotation` 会处理。

**但**：**`@Transactional` 的 `rollbackFor` 用 `@AliasFor` 覆盖后，`TransactionAspectSupport` 能正确读到**（因为它是用 `AnnotatedElementUtils` 合并注解的）。

### 3.4 切面顺序的实战

```java
// 期望顺序（从外到内）：日志 → 限流 → 分布式锁 → 事务 → 业务
@Aspect @Order(1)   class LogAspect { }          // 最外层
@Aspect @Order(2)   class RateLimitAspect { }
@Aspect @Order(3)   class LockAspect { }
// @Transactional 在 LOWEST_PRECEDENCE（最内层）
```

**注意**：**事务应该在最内层**（包住业务逻辑），而**锁应该在事务外层**（先提交后解锁）。

**但如果锁是 AOP 实现的，且 `@Order` 比事务大（更内层），就会「事务内解锁」→ 有窗口期**。

**正确**：

```java
@Aspect @Order(3)   // 比事务（LOWEST_PRECEDENCE）小 → 在事务外层
class LockAspect { }
```

### 3.5 AOP 性能

| 代理方式 | 单次调用开销 |
|---|---|
| 无代理 | 基准 |
| **CGLIB** | **+ 1~3%**（直接调用） |
| JDK 代理 | + 3~5%（反射，JDK 8+ 有优化） |
| **拦截器链 3 层** | + 5~10% |

**结论**：**AOP 开销可忽略**。真正的性能问题在**切面里的逻辑**（如切面里查 DB、发 RPC）。

**优化建议**：

```
① 切点表达式精确（避免匹配大量无关方法）
② 切面里不要做重 IO（日志异步化）
③ 避免 @Around 里创建大量对象
④ 用 @annotation 而非宽泛的 execution
```

### 3.6 生产配置清单

```
□ 是否开启 exposeProxy（需要 AopContext 时）
□ proxyTargetClass 是否明确（Boot 默认 true）
□ 切点表达式是否精确（避免误伤）
□ 切面是否加了 @Order（避免顺序混乱）
□ 切面里是否有重 IO（日志/监控异步化）
□ 切面是否吞异常（会破坏事务）
□ 是否有同类调用（@Transactional / @Async / 自定义切面）
□ 自定义注解是否 @Retention(RUNTIME)
□ @Aspect 类是否被 Spring 管理
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Spring 1.x | 只支持接口代理（JDK） |
| Spring 2.0 | 支持 AspectJ 注解（`@Aspect`）、CGLIB |
| Spring 4.3 | `@Order` 支持 |
| Spring 5.0 | 移除对 `AspectJ` 编译器的强依赖 |
| **Spring Boot 2.0** | **`spring.aop.proxy-target-class` 默认 `true`** |
| Spring 6.0 | `jakarta.*`；CGLIB 支持 `final` 类（用 `Objenesis`） |
| Spring 6.1 | 切点表达式优化 |

---

## 5. 对比与选型

### 5.1 JDK 代理 vs CGLIB

| | JDK 代理 | CGLIB |
|---|---|---|
| 前提 | 必须有接口 | 类非 `final` |
| 代理范围 | 接口方法 | 所有可覆写方法 |
| 创建速度 | **快** | 慢 |
| 调用速度 | 中 | **快** |
| 内存 | 小 | 大（生成新类） |
| **推荐** | 有接口时 | **默认（Boot 2.x+）** |

### 5.2 Spring AOP vs AspectJ

| | Spring AOP | AspectJ |
|---|---|---|
| 织入 | 运行时（代理） | 编译期/类加载期 |
| 连接点 | **仅方法** | 全部 |
| 性能 | 有开销 | **无** |
| 同类调用 | ❌ | ✅ |
| 配置 | 简单 | 需 `ajc` / `agent` |
| **推荐** | **99% 场景** | 特殊需求 |

### 5.3 切点表达式选择

| 场景 | 推荐 |
|---|---|
| 按包/类/方法名 | `execution` |
| 按注解 | **`@annotation`（首选）** |
| 按类注解 | `@within` |
| 组合 | `&&` / `\|\|` / `!` |

---

## 6. 常见坑

### 6.1 坑一：同类调用（见 2.9 ①）

**最经典的坑**。**面试必问**。

### 6.2 坑二：`private` / `final` / `static` 方法

见 2.9 ②③。

### 6.3 坑三：`@Aspect` 类没加 `@Component`

```java
@Aspect   // ❌ 不是 Bean，切面不生效
public class LogAspect { }
```

### 6.4 坑四：切点表达式漏了子包

```java
execution(* com.example.service.*.*(..))    // ❌ 不含子包
execution(* com.example.service..*.*(..))   // ✅ 含子包
```

### 6.5 坑五：`@Around` 里吞异常

```java
@Around("...")
public Object around(ProceedingJoinPoint pjp) {
    try {
        return pjp.proceed();
    } catch (Exception e) {
        log.error("", e);
        return null;   // ❌ 事务不回滚、调用方拿不到错误
    }
}
```

**修复**：重新抛出，或用 `@Order` 让事务在外层。

### 6.6 坑六：`@Around` 没 `return pjp.proceed()`

```java
@Around("...")
public Object around(ProceedingJoinPoint pjp) throws Throwable {
    pjp.proceed();      // ❌ 返回值丢了
    return null;
}
```

### 6.7 坑七：`@Around` 修改返回值类型

```java
@Around("...")
public Object around(ProceedingJoinPoint pjp) throws Throwable {
    Object result = pjp.proceed();
    return result.toString();   // ❌ 类型变了，调用方 ClassCastException
}
```

### 6.8 坑八：`@Order` 影响事务

**见 3.4**。**锁/日志切面的 `@Order` 要比事务小（更外层）**。

### 6.9 坑九：`AopContext.currentProxy()` 抛异常

**原因**：没开 `exposeProxy`，或异步线程里调用。

### 6.10 坑十：`@Transactional` 在接口上

见 2.9 ⑥。

### 6.11 坑十一：CGLIB 代理导致 `@Autowired` 按实现类注入失败

```java
@Service
public class OrderService implements OrderApi { }

@Service
public class Client {
    @Autowired
    private OrderService orderService;   // ⚠️ 如果代理是 JDK 代理 → BeanNotOfRequiredTypeException
}
```

**原因**：JDK 代理只实现 `OrderApi`，不是 `OrderService`。

**修复**：`proxyTargetClass=true`（Boot 默认）。

### 6.12 坑十二：`@PostConstruct` 里 `this` 不是代理

```java
@PostConstruct
public void init() {
    this.someTransactionalMethod();   // ❌ 事务不生效（代理还没生成）
}
```

### 6.13 坑十三：切面里 `pjp.getArgs()` 拿到的是引用

```java
@Before("...")
public void before(JoinPoint jp) {
    Object[] args = jp.getArgs();
    ((User) args[0]).setName("hacked");   // ⚠️ 直接改了目标方法的参数
}
```

**有时是故意的**（参数校验/脱敏），但要注意副作用。

### 6.14 坑十四：`@Around` 与 `@Transactional` 的锁顺序

见 3.4。**这是生产事故的高发点**。

### 6.15 坑十五：CGLIB 生成的类导致序列化失败

```java
@Service
public class Foo implements Serializable { }
// 序列化时：NotSerializableException: Foo$$EnhancerBySpringCGLIB$$xxx
```

**原因**：CGLIB 代理类没有实现 `Serializable`。

**修复**：**不要序列化 Spring Bean**；如果必须，用 `AopProxyUtils.getSingletonTarget()` 拿原始对象。

---

## 7. 自测

### 概念问

1. JDK 动态代理和 CGLIB 的原理和区别？
2. Spring 怎么决定用哪种代理？
3. AOP 代理在 Bean 生命周期的哪一步生成？

### 对比问

4. `@Before` / `@After` / `@AfterReturning` / `@AfterThrowing` / `@Around` 的执行顺序？
5. 多个切面的 `@Order` 怎么影响执行顺序？
6. Spring AOP 和 AspectJ 的区别？

### 场景问

7. 「`@Transactional` 加了但不生效」——列出 AOP 层面的原因。
8. 「切面里 catch 了异常，事务没回滚」——为什么？怎么修？
9. 「分布式锁 + 事务，锁释放时机不对」——怎么设计？

### 参考答案要点

1. JDK 代理基于接口（`Proxy` + `InvocationHandler`），生成的类实现相同接口；CGLIB 基于继承（`Enhancer` + `MethodInterceptor`），生成的类继承目标类。JDK 只能代理接口方法，CGLIB 能代理所有可覆写方法（`final`/`private`/`static` 除外）。
2. `proxyTargetClass=true` → 目标是接口则 JDK，否则 CGLIB；`proxyTargetClass=false` → 有接口则 JDK，否则 CGLIB。Spring Boot 2.x 默认 `true`。
3. `AbstractAutoProxyCreator.postProcessAfterInitialization`（初始化之后，`@PostConstruct` 之后）。
4. 正常：`Around-Before → Before → 方法 → AfterReturning → After → Around-After`；异常：`Around-Before → Before → 方法抛异常 → AfterThrowing → After → Around-After-Throwing`。
5. `@Order` 小的在外层（洋葱模型）。多切面：外层 `before` 先执行，外层 `after` 后执行。
6. Spring AOP 运行时织入（动态代理），只支持方法级连接点，有代理开销，同类调用失效；AspectJ 编译期/类加载期织入（字节码增强），支持所有连接点，无开销，同类调用有效。
7. ① 同类内部调用；② 方法非 `public`；③ `final`/`static` 方法；④ 类 `final`；⑤ 对象不是 Spring 管理；⑥ `@Aspect` 不是 Bean；⑦ 切点表达式不匹配；⑧ `@PostConstruct` 中调用；⑨ 被外层切面吞异常。
8. 事务切面在 `@Transactional` 方法外层，靠「捕获到异常」来触发回滚。自定义切面如果在内层且吞掉异常，事务切面收不到 → 不回滚。修复：自定义切面 `@Order` 大于事务（更内层）且重新抛出；或事务切面在外层时不要吞。
9. 锁必须在**事务外层**：加锁 → 开事务 → 提交 → 解锁。用 `@Order` 让锁切面的 `Order` 小于事务切面（更外层），或用编程式事务 + 手动锁。

---

## 8. 延伸阅读

- 上一章：依赖注入与循环依赖
- 下一章：Spring MVC 请求处理全链路
- Spring 官方文档「Aspect Oriented Programming」
- 《Spring 揭秘》第 5 章
- 第 8 卷第 8 章：Spring 事务（AOP 的最大应用）
- [专题 A 第 6 章：反射、注解、动态代理与 SPI](../专题A-工程化与语言进阶/06-反射与注解.md)

---

**下一章** → [第 6 章 · Spring MVC 请求处理全链路](06-Spring-MVC请求处理全链路.md)