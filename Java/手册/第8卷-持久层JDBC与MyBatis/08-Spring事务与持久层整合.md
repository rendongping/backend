# 第 8 章 · Spring 事务与持久层整合

> **一句话结论**：Spring 事务的本质是 **AOP 代理 + `ThreadLocal` 绑定连接 + `PlatformTransactionManager`**。
> **`@Transactional` 失效的场景有 12 种**，绝大多数源于「代理没生效」或「异常没被识别」。
> **事务的三大杀手**：**长事务占连接**、**事务里做 RPC**、**同类内部调用**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. Spring AOP 的动态代理（JDK / CGLIB） | 第 9 卷第 5 章 |
| 2. `ThreadLocal` | 第 5 卷第 11 章 |
| 3. 数据库隔离级别与 MVCC | 第 7 卷第 7、8 章 |

---

## 1. 它解决什么问题

### 1.1 手写事务的问题

```java
// JDBC 手写事务
Connection conn = dataSource.getConnection();
try {
    conn.setAutoCommit(false);
    dao1.update(conn, ...);
    dao2.update(conn, ...);
    conn.commit();
} catch (Exception e) {
    conn.rollback();
    throw e;
} finally {
    conn.setAutoCommit(true);
    conn.close();
}
```

**问题**：

| 问题 | 说明 |
|---|---|
| **连接要手动传递** | 每个 DAO 方法都要多一个 `Connection` 参数 |
| **重复代码** | 每个业务方法都写一遍 |
| **容易漏** | 忘记 `rollback`、忘记恢复 `autoCommit` |
| **无法组合** | 方法 A 调用方法 B，B 也想用事务 → 嵌套问题 |
| **无法跨 DAO** | MyBatis 的 `SqlSession`、JDBC 的 `Connection` 要统一 |

**Spring 事务解决的就是「事务边界声明化 + 连接自动传递」**。

### 1.2 Spring 事务的分层

```
@Transactional（声明）
      ↓
TransactionInterceptor（AOP 拦截）
      ↓
PlatformTransactionManager（事务管理器）
      ↓
DataSourceTransactionManager（JDBC 实现）
      ↓
DataSourceUtils.getConnection() → ThreadLocal 取连接
      ↓
Connection.setAutoCommit(false) / commit() / rollback()
```

---

## 2. 核心原理

### 2.1 三个核心接口

| 接口 | 作用 |
|---|---|
| **`PlatformTransactionManager`** | 事务管理器（`getTransaction` / `commit` / `rollback`） |
| **`TransactionDefinition`** | 事务定义（传播行为、隔离级别、超时、只读） |
| **`TransactionStatus`** | 事务状态（是否新事务、是否已完成、是否 rollback-only） |

```java
public interface PlatformTransactionManager {
    TransactionStatus getTransaction(TransactionDefinition definition);
    void commit(TransactionStatus status);
    void rollback(TransactionStatus status);
}
```

**常见实现**：

| 实现 | 场景 |
|---|---|
| `DataSourceTransactionManager` | **JDBC / MyBatis（单数据源）** |
| `JpaTransactionManager` | JPA / Hibernate |
| `JtaTransactionManager` | 分布式事务（XA） |
| `ChainedTransactionManager` | 多数据源（已废弃，用 `@Transactional` + 多 TM） |

### 2.2 `@Transactional` 的执行流程

```java
// TransactionInterceptor.invoke
public Object invoke(MethodInvocation invocation) {
    // ① 获取事务属性（解析 @Transactional 注解）
    TransactionAttributeSource tas = getTransactionAttributeSource();
    TransactionAttribute txAttr = tas.getTransactionAttribute(method, targetClass);

    // ② 确定事务管理器
    PlatformTransactionManager tm = determineTransactionManager(txAttr);

    // ③ 开启事务（或加入已有事务）
    TransactionInfo txInfo = createTransactionIfNecessary(tm, txAttr, joinpointIdentification);

    Object retVal;
    try {
        // ④ 执行目标方法
        retVal = invocation.proceedWithInvocation();
    } catch (Throwable ex) {
        // ⑤ 异常 → 判断是否回滚
        completeTransactionAfterThrowing(txInfo, ex);
        throw ex;
    } finally {
        // ⑥ 清理 ThreadLocal
        cleanupTransactionInfo(txInfo);
    }

    // ⑦ 提交
    commitTransactionAfterReturning(txInfo);
    return retVal;
}
```

**关键点**：

- **异常时**：`completeTransactionAfterThrowing` 判断 `rollbackOn(ex)`
- **正常返回时**：`commitTransactionAfterReturning`

### 2.3 连接是怎么在 DAO 之间共享的

**核心：`TransactionSynchronizationManager`（`ThreadLocal`）**。

```java
public abstract class TransactionSynchronizationManager {
    // 当前线程绑定的资源（DataSource → ConnectionHolder）
    private static final ThreadLocal<Map<Object, Object>> resources =
            new NamedThreadLocal<>("Transactional resources");

    // 当前线程的事务同步器
    private static final ThreadLocal<Set<TransactionSynchronization>> synchronizations = ...;

    // 当前事务是否只读
    private static final ThreadLocal<Boolean> currentTransactionReadOnly = ...;

    // 当前事务隔离级别
    private static final ThreadLocal<Integer> currentTransactionIsolationLevel = ...;

    // 当前事务是否活跃
    private static final ThreadLocal<Boolean> actualTransactionActive = ...;
}
```

**流程**：

```
① @Transactional 方法进入
   → DataSourceTransactionManager.doBegin()
   → conn = dataSource.getConnection()
   → conn.setAutoCommit(false)
   → TransactionSynchronizationManager.bindResource(dataSource, new ConnectionHolder(conn))

② MyBatis 执行 SQL
   → SpringManagedTransaction.getConnection()
   → DataSourceUtils.getConnection(dataSource)
       → 先从 ThreadLocal 找 ConnectionHolder
       → 找到 → 复用（同一个连接！）
       → 没找到 → 新建（无事务场景）

③ 方法返回
   → commit()
   → TransactionSynchronizationManager.unbindResource(dataSource)
   → conn.close()（还回池）
```

**这就是「一个事务一个连接」的实现**。

### 2.4 `DataSourceUtils` 的关键逻辑

```java
public static Connection doGetConnection(DataSource dataSource) throws SQLException {
    // ① 先看 ThreadLocal 有没有绑定
    ConnectionHolder conHolder = (ConnectionHolder)
            TransactionSynchronizationManager.getResource(dataSource);

    if (conHolder != null && (conHolder.hasConnection() || conHolder.isSynchronizedWithTransaction())) {
        conHolder.requested();
        if (!conHolder.hasConnection()) {
            conHolder.setConnection(fetchConnection(dataSource));
        }
        return conHolder.getConnection();   // ✅ 复用
    }

    // ② 没有 → 新建
    Connection con = fetchConnection(dataSource);

    // ③ 如果有活跃事务 → 绑定到 ThreadLocal
    if (TransactionSynchronizationManager.isSynchronizationActive()) {
        ConnectionHolder holderToUse = conHolder;
        if (holderToUse == null) {
            holderToUse = new ConnectionHolder(con);
        } else {
            holderToUse.setConnection(con);
        }
        holderToUse.requested();
        TransactionSynchronizationManager.bindResource(dataSource, holderToUse);
    }

    return con;
}
```

**关键理解**：**`DataSourceUtils.getConnection()` ≠ `dataSource.getConnection()`**。

- `dataSource.getConnection()`：**总是新建**（从池借一条）
- `DataSourceUtils.getConnection()`：**优先复用 ThreadLocal 里的**

**坑**：**手写 `dataSource.getConnection()` 会脱离事务**。

```java
@Transactional
public void wrong() {
    Connection conn = dataSource.getConnection();   // ❌ 新连接，不在事务里
    // 这里的操作不会随事务回滚
}
```

### 2.5 事务传播行为（7 种）

| 传播行为 | 含义 | 场景 |
|---|---|---|
| **`REQUIRED`**（默认） | 有事务就加入，没有就新建 | **99% 的场景** |
| **`REQUIRES_NEW`** | **总是新建**，挂起当前事务 | 日志记录、独立提交 |
| **`SUPPORTS`** | 有就加入，没有就非事务执行 | 查询 |
| `NOT_SUPPORTED` | 非事务执行，挂起当前事务 | 耗时操作 |
| `MANDATORY` | 必须有事务，否则抛异常 | 强制在事务内调用 |
| `NEVER` | 必须无事务，否则抛异常 | 禁止事务 |
| **`NESTED`** | 嵌套事务（Savepoint） | 部分回滚 |

#### `REQUIRED` 的细节

```java
@Transactional(propagation = Propagation.REQUIRED)
public void a() {
    b();   // b 也是 REQUIRED
}

@Transactional(propagation = Propagation.REQUIRED)
public void b() {
    // b 加入 a 的事务
    // b 抛异常 → 整个事务回滚（a 的操作也没了）
}
```

**关键**：**内层方法抛异常，即使被外层 catch，事务也会被标记 `rollback-only`**。

```java
@Transactional
public void a() {
    try {
        b();   // b 抛异常
    } catch (Exception e) {
        // 吞掉异常
    }
    // 继续执行
}
// 结果：UnexpectedRollbackException: Transaction rolled back because it has been marked as rollback-only
```

**原因**：`b` 的事务拦截器捕获异常后，调用 `txInfo.getTransactionStatus().setRollbackOnly()`。**外层提交时发现是 rollback-only → 抛 `UnexpectedRollbackException`**。

**这是 `@Transactional` 最经典的坑之一**。

#### `REQUIRES_NEW` 的细节

```java
@Transactional(propagation = Propagation.REQUIRES_NEW)
public void logOperation() {
    // 新事务，独立提交
    // 外层事务回滚不影响这里
}
```

**原理**：

```
① 挂起当前事务（把 ConnectionHolder 从 ThreadLocal 解绑，暂存）
② 新建连接，开启新事务
③ 执行
④ 提交新事务
⑤ 恢复原事务（重新绑定 ThreadLocal）
```

**坑**：

- **需要两个连接**（原事务占一个，新事务占一个）→ **连接池要够大**
- **死锁风险**：外层事务锁了行，内层新事务也要锁同一行 → **自我死锁**

```java
@Transactional
public void a() {
    orderMapper.updateStatus(1L, 2);   // 锁住 id=1 的行
    try {
        b();   // REQUIRES_NEW，也要更新 id=1 → 等待自己释放锁 → 死锁
    } catch (Exception e) { }
}

@Transactional(propagation = Propagation.REQUIRES_NEW)
public void b() {
    orderMapper.updateStatus(1L, 3);
}
```

**结论**：**`REQUIRES_NEW` 要谨慎**，尤其是操作同一批数据时。

#### `NESTED` 的细节

```java
@Transactional(propagation = Propagation.NESTED)
public void b() { ... }
```

**原理**：**JDBC Savepoint**。

```java
// 外层
conn.setAutoCommit(false);
Savepoint sp = conn.setSavepoint();   // 内层开始

try {
    // 内层操作
} catch (Exception e) {
    conn.rollback(sp);   // 回滚到 savepoint（外层操作保留）
}
```

**与 `REQUIRES_NEW` 的区别**：

| | `NESTED` | `REQUIRES_NEW` |
|---|---|---|
| 连接数 | **1 个**（同一连接） | 2 个 |
| 外层回滚 | **内层一起回滚** | 内层已提交，不回滚 |
| 内层回滚 | 只回滚内层 | 只回滚内层 |
| 实现 | Savepoint | 新连接 + 挂起 |
| 数据库支持 | 需支持 Savepoint（MySQL 支持） | 都支持 |

**`NESTED` 的限制**：**只有 `DataSourceTransactionManager` 支持**（`JtaTransactionManager` 不支持）。

**坑**：`NESTED` 内层抛异常被外层 catch 后，**外层必须自己决定是否回滚**——内层已回滚到 savepoint，外层事务仍可提交。

### 2.6 隔离级别

```java
@Transactional(isolation = Isolation.REPEATABLE_READ)
```

| 级别 | 脏读 | 不可重复读 | 幻读 |
|---|---|---|---|
| `READ_UNCOMMITTED` | ✅ 可能 | ✅ | ✅ |
| `READ_COMMITTED` | ❌ | ✅ | ✅ |
| **`REPEATABLE_READ`** | ❌ | ❌ | ⚠️ InnoDB 用 MVCC + 间隙锁基本解决 |
| `SERIALIZABLE` | ❌ | ❌ | ❌ |

**`DEFAULT`**：**跟随数据库**（MySQL 是 `REPEATABLE_READ`，Oracle 是 `READ_COMMITTED`）。

**建议**：**用 `DEFAULT`**，不要显式指定（跨库迁移时行为一致）。

**注意**：**`@Transactional(isolation=...)` 只在新建事务时生效**，加入已有事务时被忽略。

### 2.7 `rollbackFor` 的坑

```java
@Transactional   // 默认只回滚 RuntimeException 和 Error
public void a() throws Exception {
    throw new Exception("checked");   // ❌ 不回滚！
}
```

**`rollbackOn` 的默认逻辑**：

```java
public boolean rollbackOn(Throwable ex) {
    return (ex instanceof RuntimeException || ex instanceof Error);
}
```

**修复**：

```java
@Transactional(rollbackFor = Exception.class)
```

**规范**：**永远写 `@Transactional(rollbackFor = Exception.class)`**。

**`noRollbackFor`**：

```java
@Transactional(noRollbackFor = BizWarningException.class)
```

### 2.8 `readOnly` 的优化

```java
@Transactional(readOnly = true)
public List<Order> list() { ... }
```

**作用**：

| 层面 | 效果 |
|---|---|
| **MySQL** | 优化器知道是只读，**减少一些开销**（很小） |
| **Hibernate** | **不跟踪实体快照**（性能提升明显） |
| **MyBatis** | 几乎无影响 |
| **主从路由** | 可据此路由到从库 |

**注意**：**`readOnly=true` 时执行写操作会抛异常**（`Connection.setReadOnly(true)` 后 MySQL 拒绝写）。

**但**：**MySQL 的 `setReadOnly` 只是提示**，不强制。**真正强制需要 `START TRANSACTION READ ONLY`**。

### 2.9 事务超时

```java
@Transactional(timeout = 5)   // 5 秒
```

**实现**：`DataSourceTransactionManager` 调用 `Statement.setQueryTimeout()`。

**注意**：

- **超时后抛 `TransactionTimedOutException`**
- **只对 `Statement` 生效**，**不中断正在执行的 SQL**（MySQL 会 `KILL QUERY`）
- **业务代码里的 sleep 不计入**（只算 SQL 执行时间）

**坑**：**`timeout` 对长事务无效**（比如事务里有 RPC 调用，超时不会触发）。

### 2.10 `@Transactional` 失效的 12 种场景

#### ① 同类内部调用（最常见）

```java
@Service
public class OrderService {
    public void a() {
        this.b();   // ❌ this 是原始对象，不是代理
    }

    @Transactional
    public void b() { ... }
}
```

**原因**：**AOP 代理只拦截「从外部进来的调用」**。`this.b()` 走的是原始对象。

**修复**：

```java
// 方案 1：注入自身
@Autowired
private OrderService self;
public void a() { self.b(); }

// 方案 2：AopContext（需开启 exposeProxy）
@EnableAspectJAutoProxy(exposeProxy = true)
public void a() { ((OrderService) AopContext.currentProxy()).b(); }

// 方案 3：拆到不同类（推荐）
```

#### ② 方法不是 `public`

```java
@Transactional
private void b() { ... }   // ❌ Spring 5 及之前：不生效
```

**原因**：**CGLIB 代理无法覆写 `private`/`final`/`static` 方法**。

**Spring 6 的变化**：**支持 `protected` 和包级私有方法**（基于 `MethodValidation` 的改进），但 **`private` 仍不支持**。

**规范**：**`@Transactional` 只加在 `public` 方法上**。

#### ③ 类没有被 Spring 管理

```java
public class OrderService {   // ❌ 没有 @Service
    @Transactional
    public void a() { ... }
}
```

#### ④ 异常被吞掉

```java
@Transactional
public void a() {
    try {
        dao.update();
    } catch (Exception e) {
        log.error("失败", e);   // ❌ 吞掉异常，Spring 认为成功
    }
}
```

**修复**：**重新抛出**，或 `TransactionAspectSupport.currentTransactionStatus().setRollbackOnly()`。

#### ⑤ 异常类型不匹配

```java
@Transactional   // 默认只回滚 RuntimeException
public void a() throws IOException {
    throw new IOException();   // ❌ 不回滚
}
```

#### ⑥ 传播行为是 `NOT_SUPPORTED` / `NEVER`

```java
@Transactional(propagation = Propagation.NOT_SUPPORTED)
public void a() { ... }   // 明确不要事务
```

#### ⑦ 数据库引擎不支持事务

```sql
CREATE TABLE t_log (...) ENGINE = MyISAM;   -- ❌ MyISAM 不支持事务
```

**修复**：**用 InnoDB**。

#### ⑧ 多数据源未指定事务管理器

```java
@Transactional   // ❌ 不知道用哪个 TM
public void a() { ... }
```

**修复**：

```java
@Transactional(transactionManager = "orderTransactionManager")
```

#### ⑨ 事务方法被 `final` / `static` 修饰

```java
@Transactional
public final void a() { ... }   // ❌ CGLIB 无法代理 final
```

#### ⑩ 使用 `@Async` + `@Transactional`

```java
@Async
@Transactional
public void a() { ... }
```

**问题**：**`@Async` 和 `@Transactional` 的执行顺序不确定**。如果 `@Async` 先执行（在另一个线程），事务拦截器在**异步线程**里开启事务——**可能有效但语义混乱**；如果 `@Transactional` 先执行，事务在主线程开启，**异步线程拿不到**。

**修复**：**拆成两个方法**。

#### ⑪ 事务方法在 `@PostConstruct` 中调用

```java
@PostConstruct
public void init() {
    this.a();   // ❌ 此时代理还没生成
}
```

**修复**：用 `ApplicationRunner` 或 `@EventListener(ApplicationReadyEvent.class)`。

#### ⑫ 切面顺序问题

```java
@Around("...")
public Object around(ProceedingJoinPoint pjp) {
    // 自定义切面在事务切面之前执行
    // 如果自定义切面吞掉异常 → 事务不回滚
}
```

**修复**：`@Order` 控制顺序，**事务切面应该最后执行**（`Ordered.LOWEST_PRECEDENCE`）。

### 2.11 `TransactionSynchronization` 钩子

```java
@Transactional
public void createOrder(Order order) {
    orderMapper.insert(order);

    // 注册事务提交后的回调
    TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
        @Override
        public void afterCommit() {
            // 事务已提交 → 发 MQ、发短信、删缓存
            mqProducer.send("order.created", order.getId());
        }

        @Override
        public void afterCompletion(int status) {
            if (status == STATUS_ROLLED_BACK) {
                log.warn("事务回滚, orderId={}", order.getId());
            }
        }
    });
}
```

**价值**：**解决「事务提交后再执行副作用」的问题**。

**典型场景**：

| 场景 | 为什么必须在 `afterCommit` |
|---|---|
| **发 MQ** | 事务回滚了但消息发了 → 下游收到脏数据 |
| **删缓存** | 事务未提交就删缓存 → 其他线程读到旧数据回填 |
| **发通知** | 同上 |
| **写审计日志** | 同上 |

**Spring 4.2+ 的简化**：

```java
@TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
public void onOrderCreated(OrderCreatedEvent event) {
    mqProducer.send(...);
}
```

**注意**：`@TransactionalEventListener` **默认只在有事务时触发**（`fallbackExecution = false`）。无事务时不执行。

### 2.12 事务中的缓存一致性

```java
@Transactional
public void updateUser(User user) {
    userMapper.updateById(user);
    redisTemplate.delete("user:" + user.getId());   // ❌ 事务未提交就删缓存
    // 此时其他线程读缓存 → 未命中 → 回查 DB（读到旧值）→ 回填旧值
    // 事务提交后 → 缓存是旧值 → 数据不一致
}
```

**修复**：

```java
@Transactional
public void updateUser(User user) {
    userMapper.updateById(user);
    TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
        @Override
        public void afterCommit() {
            redisTemplate.delete("user:" + user.getId());   // ✅ 提交后删
        }
    });
}
```

**更严谨的方案**：**延迟双删** 或 **订阅 binlog（Canal）**。详见第 10 卷。

### 2.13 长事务的危害与治理

**危害**：

| 危害 | 说明 |
|---|---|
| **占用连接** | 连接池被耗尽 |
| **锁持有时间长** | 阻塞其他事务 → 死锁风险 |
| **undo log 膨胀** | MVCC 快照无法释放 → 表空间暴涨 |
| **主从延迟** | 大事务在从库回放慢 |
| **回滚代价高** | 回滚 10 万行要很久 |

**常见长事务来源**：

```java
@Transactional
public void process() {
    List<Order> orders = orderMapper.selectList(...);   // 查 10 万条
    for (Order o : orders) {
        httpClient.callRemote(o);          // ❌ 循环 RPC，每次 100ms → 2.7 小时
        orderMapper.updateById(o);
    }
}
```

**治理方案**：

```java
// ① RPC 移到事务外
public void process() {
    List<Order> orders = orderMapper.selectList(...);
    for (Order o : orders) {
        RemoteResult r = httpClient.callRemote(o);   // 事务外
        // 收集结果
    }
    // 事务内只做 DB 操作
    transactionTemplate.execute(status -> {
        orders.forEach(orderMapper::updateById);
        return null;
    });
}

// ② 分批处理
for (List<Order> batch : Lists.partition(orders, 500)) {
    transactionTemplate.execute(status -> {
        batch.forEach(orderMapper::updateById);
        return null;
    });
}

// ③ 用编程式事务精确控制边界
```

**监控**：

```sql
-- MySQL 查长事务
SELECT trx_id, trx_state, trx_started,
       TIMESTAMPDIFF(SECOND, trx_started, NOW()) AS duration_sec,
       trx_mysql_thread_id, trx_query
FROM information_schema.innodb_trx
WHERE TIMESTAMPDIFF(SECOND, trx_started, NOW()) > 10
ORDER BY duration_sec DESC;
```

**Spring 侧监控**：

```java
@Component
public class LongTransactionDetector {
    @Around("@annotation(org.springframework.transaction.annotation.Transactional)")
    public Object detect(ProceedingJoinPoint pjp) throws Throwable {
        long start = System.currentTimeMillis();
        try {
            return pjp.proceed();
        } finally {
            long cost = System.currentTimeMillis() - start;
            if (cost > 3000) {
                log.warn("长事务告警: {} 耗时 {}ms", pjp.getSignature(), cost);
            }
        }
    }
}
```

### 2.14 编程式事务

```java
@Autowired
private TransactionTemplate transactionTemplate;

public void doWork() {
    // 有返回值
    String result = transactionTemplate.execute(status -> {
        orderMapper.insert(order);
        if (someCondition) {
            status.setRollbackOnly();   // 手动标记回滚
        }
        return "ok";
    });

    // 无返回值
    transactionTemplate.executeWithoutResult(status -> {
        orderMapper.insert(order);
    });
}
```

**配置**：

```java
@Bean
public TransactionTemplate transactionTemplate(PlatformTransactionManager tm) {
    TransactionTemplate tt = new TransactionTemplate(tm);
    tt.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRED);
    tt.setIsolationLevel(TransactionDefinition.ISOLATION_DEFAULT);
    tt.setTimeout(30);
    return tt;
}
```

**编程式 vs 声明式**：

| | 声明式 `@Transactional` | 编程式 `TransactionTemplate` |
|---|---|---|
| 简洁 | ✅ | ❌ |
| 粒度 | 方法级 | **代码块级** |
| 失效风险 | **高**（12 种场景） | **无** |
| 适合 | 常规业务 | **精确控制、循环内事务** |

**规范**：**主流程用声明式，循环/动态边界用编程式**。

### 2.15 MyBatis 与 Spring 的整合原理

```xml
<dependency>
    <groupId>org.mybatis.spring.boot</groupId>
    <artifactId>mybatis-spring-boot-starter</artifactId>
    <version>3.0.3</version>
</dependency>
```

**关键类**：

| 类 | 作用 |
|---|---|
| `SqlSessionFactoryBean` | 创建 `SqlSessionFactory` |
| `MapperFactoryBean` | 为每个 Mapper 接口生成代理 |
| `MapperScannerConfigurer` / `@MapperScan` | 扫描 Mapper 接口 |
| **`SqlSessionTemplate`** | **线程安全的 `SqlSession`**，与 Spring 事务集成 |
| **`SpringManagedTransaction`** | **从 `DataSourceUtils` 取连接**（关键！） |

**`SqlSessionTemplate` 的核心**：

```java
public class SqlSessionTemplate implements SqlSession {
    private final SqlSessionFactory sqlSessionFactory;
    private final ExecutorType executorType;
    private final SqlSessionProxy sqlSessionProxy;   // 动态代理

    public SqlSessionTemplate(SqlSessionFactory factory, ExecutorType executorType) {
        this.sqlSessionProxy = (SqlSession) newProxyInstance(
                SqlSessionFactory.class.getClassLoader(),
                new Class[]{SqlSession.class},
                new SqlSessionInterceptor());
    }

    // 关键：每次调用都从 TransactionSynchronizationManager 取 SqlSession
    private class SqlSessionInterceptor implements InvocationHandler {
        public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
            SqlSession sqlSession = getSqlSession(
                    SqlSessionTemplate.this.sqlSessionFactory,
                    SqlSessionTemplate.this.executorType,
                    SqlSessionTemplate.this.exceptionTranslator);
            try {
                Object result = method.invoke(sqlSession, args);
                if (!isSqlSessionTransactional(sqlSession, SqlSessionTemplate.this.sqlSessionFactory)) {
                    sqlSession.commit(true);   // 无事务 → 自动提交
                }
                return result;
            } catch (Throwable t) {
                if (sqlSession != null) {
                    closeSqlSession(sqlSession, SqlSessionTemplate.this.sqlSessionFactory);
                }
                throw t;
            }
        }
    }
}
```

**`getSqlSession` 的逻辑**：

```java
public static SqlSession getSqlSession(SqlSessionFactory factory, ExecutorType executorType, ...) {
    // ① 从 ThreadLocal 找 SqlSessionHolder
    SqlSessionHolder holder = (SqlSessionHolder) TransactionSynchronizationManager.getResource(factory);

    if (holder != null && holder.isSynchronizedWithTransaction()) {
        holder.requested();
        return holder.getSqlSession();   // ✅ 复用（同一事务用同一个 SqlSession）
    }

    // ② 没有 → 新建
    SqlSession session = factory.openSession(executorType);
    if (TransactionSynchronizationManager.isSynchronizationActive()) {
        TransactionSynchronizationManager.bindResource(factory, new SqlSessionHolder(session, ...));
    }
    return session;
}
```

**结论**：

- **有事务**：同一事务内**复用同一个 `SqlSession`** → **一级缓存生效**
- **无事务**：每次调用新建 `SqlSession`，用完立即 commit + close → **一级缓存不跨调用**

**这就是「MyBatis 一级缓存只在事务内有效」的根源**。

### 2.16 多数据源事务

```java
@Configuration
public class TxConfig {
    @Bean("orderTxManager")
    public PlatformTransactionManager orderTxManager(@Qualifier("orderDataSource") DataSource ds) {
        return new DataSourceTransactionManager(ds);
    }

    @Bean("userTxManager")
    public PlatformTransactionManager userTxManager(@Qualifier("userDataSource") DataSource ds) {
        return new DataSourceTransactionManager(ds);
    }
}
```

```java
@Transactional(transactionManager = "orderTxManager")
public void createOrder() { ... }
```

**跨库事务**：**单机 `DataSourceTransactionManager` 做不到**，需要：

- **XA / JTA**（性能差，少用）
- **Seata AT / TCC / SAGA**（详见第 9 卷）
- **本地消息表 / 事务消息**（最终一致）

---

## 3. 正确用法

### 3.1 标准模板

```java
@Service
@RequiredArgsConstructor
public class OrderServiceImpl implements OrderService {

    private final OrderMapper orderMapper;
    private final StockClient stockClient;

    @Override
    @Transactional(rollbackFor = Exception.class, timeout = 10)
    public Long createOrder(CreateOrderCmd cmd) {
        // ① 事务内只做 DB 操作
        Order order = buildOrder(cmd);
        orderMapper.insert(order);

        for (OrderItem item : cmd.getItems()) {
            item.setOrderId(order.getId());
        }
        orderItemMapper.insertBatch(cmd.getItems());

        // ② 扣减库存（本地表，事务内）
        int rows = stockMapper.deduct(cmd.getSkuId(), cmd.getQuantity());
        if (rows == 0) {
            throw new BizException("库存不足");
        }

        // ③ 事务提交后的副作用
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCommit() {
                mqProducer.send("order.created", order.getId());
            }
        });

        return order.getId();
    }
}
```

### 3.2 事务边界的设计原则

```
① 事务尽量短：只包 DB 操作
② 不要在事务里做：RPC、文件 IO、消息发送、缓存预热
③ 事务方法只调用 DAO，不调用其他 Service（除非明确要加入事务）
④ 查询不加事务（或用 readOnly = true）
⑤ 循环内不要开事务（用批量操作或编程式事务分批）
```

### 3.3 事务 + 分布式锁的顺序

```java
// ❌ 错误：先加锁，后开事务，锁在事务外释放
public void wrong(Long id) {
    lock.lock();
    try {
        transactionTemplate.execute(status -> {
            doBiz(id);
            return null;
        });
    } finally {
        lock.unlock();
    }
}
// 问题：事务提交后锁已释放，其他线程可能读到未提交的数据？不会，因为提交在 unlock 前
// 但：如果 unlock 在 commit 之后，中间有窗口 → 其他线程拿到锁，读到已提交数据 → 正确

// ❌ 真正的问题：锁在事务内释放
@Transactional
public void wrong2(Long id) {
    lock.lock();
    try {
        doBiz(id);
    } finally {
        lock.unlock();   // ❌ 事务还没提交就释放锁
    }
}
// 其他线程拿到锁 → 读到旧数据 → 重复处理
```

**正确顺序**：

```java
public void correct(Long id) {
    lock.lock();
    try {
        // 锁内、事务内
        transactionTemplate.execute(status -> {
            doBiz(id);
            return null;
        });
        // 事务已提交
    } finally {
        lock.unlock();   // ✅ 提交后再释放
    }
}
```

### 3.4 事务中的幂等设计

```java
@Transactional(rollbackFor = Exception.class)
public void handlePaymentCallback(PaymentCallback cmd) {
    // ① 幂等表：唯一索引防重
    try {
        idempotentMapper.insert(new Idempotent(cmd.getRequestId()));
    } catch (DuplicateKeyException e) {
        log.info("重复请求，忽略: {}", cmd.getRequestId());
        return;
    }

    // ② 业务处理
    orderMapper.updateStatus(cmd.getOrderId(), PAID);
}
```

**关键**：**幂等记录和业务操作在同一个事务里**。

### 3.5 事务监控

```java
@Component
@Aspect
@Order(Ordered.LOWEST_PRECEDENCE)   // 在事务切面外层
public class TransactionMetricsAspect {

    private final MeterRegistry registry;

    @Around("@annotation(org.springframework.transaction.annotation.Transactional)")
    public Object measure(ProceedingJoinPoint pjp) throws Throwable {
        Timer.Sample sample = Timer.start(registry);
        String status = "success";
        try {
            return pjp.proceed();
        } catch (Throwable t) {
            status = "error";
            throw t;
        } finally {
            sample.stop(Timer.builder("tx.duration")
                    .tag("method", pjp.getSignature().toShortString())
                    .tag("status", status)
                    .publishPercentiles(0.5, 0.95, 0.99)
                    .register(registry));
        }
    }
}
```

### 3.6 生产配置清单

```yaml
spring:
  transaction:
    default-timeout: 30s
    rollback-on-commit-failure: true
```

```java
// 全局统一 rollbackFor（避免每个方法都写）
@Configuration
public class TxConfig {
    @Bean
    public TransactionInterceptor transactionInterceptor(PlatformTransactionManager tm) {
        NameMatchTransactionAttributeSource source = new NameMatchTransactionAttributeSource();
        RuleBasedTransactionAttribute attr = new RuleBasedTransactionAttribute();
        attr.setRollbackRuleAttribute(new RollbackRuleAttribute(Exception.class));
        attr.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRED);
        attr.setTimeout(30);
        source.addTransactionalMethod("*", attr);

        return new TransactionInterceptor(tm, source);
    }
}
```

**注意**：**这会影响所有方法**，慎用。**推荐显式写 `rollbackFor`**。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| Spring 2.0 | 引入 `@Transactional` |
| Spring 3.0 | 支持 Java Config |
| Spring 4.2 | `@TransactionalEventListener` |
| Spring 5.0 | 支持 `@Transactional` 在接口上（不推荐） |
| **Spring 6.0** | **支持 `protected` / 包级私有方法**；`@Transactional` 注解在 `jakarta.transaction` 下 |
| Spring Boot 3.x | 默认 `jakarta.transaction.Transactional` 也可用 |
| **Spring Framework 6.1** | 支持 `@Transactional` 的 `rollbackOn` 细粒度控制 |

**注意**：**Spring 6 移除了对 `javax.transaction` 的支持**，升级时需把 `javax.*` 改 `jakarta.*`。

---

## 5. 对比与选型

### 5.1 声明式 vs 编程式

| | `@Transactional` | `TransactionTemplate` |
|---|---|---|
| 简洁性 | **✅** | ❌ |
| 粒度 | 方法 | **代码块** |
| 失效风险 | **12 种** | **0** |
| 事务边界可见性 | 差（隐式） | **好（显式）** |
| 循环内事务 | ❌ | **✅** |
| 推荐 | 常规业务 | 精确控制 |

### 5.2 传播行为选择

| 场景 | 传播行为 |
|---|---|
| 常规业务方法 | `REQUIRED` |
| 记录日志/审计（独立提交） | `REQUIRES_NEW` |
| 查询 | `SUPPORTS` / `readOnly` |
| 发 MQ、调外部 API | `NOT_SUPPORTED` |
| 部分回滚（子流程） | `NESTED` |

### 5.3 分布式事务方案

| 方案 | 一致性 | 性能 | 侵入性 |
|---|---|---|---|
| **本地消息表** | 最终一致 | **高** | 中 |
| **事务消息（RocketMQ）** | 最终一致 | 高 | 中 |
| **Seata AT** | 最终一致 | 中 | **低** |
| **Seata TCC** | 最终一致 | 中 | 高 |
| **Seata SAGA** | 最终一致 | 中 | 中 |
| **XA / 2PC** | **强一致** | **低** | 低 |

**推荐**：**优先本地消息表 / 事务消息**（不引入额外组件），复杂场景用 Seata。

---

## 6. 常见坑

### 6.1 坑一：同类内部调用

见 2.10 ①。**最常见的 `@Transactional` 失效原因**。

### 6.2 坑二：`rollbackFor` 没写

```java
@Transactional   // checked 异常不回滚
public void a() throws IOException { throw new IOException(); }
```

**规范**：**永远写 `rollbackFor = Exception.class`**。

### 6.3 坑三：异常被 catch 吞掉

```java
@Transactional
public void a() {
    try { b(); } catch (Exception e) { log.error("", e); }   // ❌ 不回滚
}
```

**修复**：**重新抛出**或 `setRollbackOnly()`。

### 6.4 坑四：`UnexpectedRollbackException`

**现象**：外层方法正常返回，但事务被回滚。

**原因**：内层 `REQUIRED` 方法抛异常被外层 catch，事务被标记 `rollback-only`。

**修复**：

```java
// ① 内层用 REQUIRES_NEW（独立事务）
@Transactional(propagation = Propagation.REQUIRES_NEW)

// ② 外层不 catch，让它抛出去
// ③ 用 NESTED（Savepoint）
```

### 6.5 坑五：`REQUIRES_NEW` 自我死锁

见 2.5。**外层锁行 + 内层新事务锁同一行 → 死锁**。

### 6.6 坑六：事务里做 RPC

```java
@Transactional
public void a() {
    dao.update();
    httpClient.call();   // ❌ 3 秒，连接被占用
}
```

**修复**：**RPC 移到事务外**。

### 6.7 坑七：事务里发 MQ

```java
@Transactional
public void a() {
    dao.insert(order);
    mq.send("order.created");   // ❌ 事务回滚了，消息已发
}
```

**修复**：`TransactionSynchronization.afterCommit` 或 `@TransactionalEventListener`。

### 6.8 坑八：事务里删缓存

见 2.12。**用 `afterCommit`**。

### 6.9 坑九：`@Transactional` 加在接口上

```java
public interface OrderService {
    @Transactional   // ❌ 不推荐
    void create();
}
```

**原因**：**CGLIB 代理时注解在接口上可能不生效**（取决于 `proxyTargetClass`）。

**规范**：**加在实现类的方法上**。

### 6.10 坑十：`@Async` + `@Transactional`

见 2.10 ⑩。**拆成两个方法**。

### 6.11 坑十一：多数据源未指定 TM

```java
@Transactional(transactionManager = "orderTxManager")
```

**否则**：用默认 TM，可能操作错库。

### 6.12 坑十二：`readOnly=true` 却写数据

```java
@Transactional(readOnly = true)
public void a() {
    orderMapper.insert(order);   // ❌ Connection is read-only
}
```

### 6.13 坑十三：MyISAM 表不支持事务

```sql
SHOW TABLE STATUS WHERE Name = 't_log';   -- Engine: MyISAM → 无事务
```

### 6.14 坑十四：事务未生效但代码"看起来"正确

**排查清单**：

```
① 类是否有 @Service / @Component？
② 方法是否 public？
③ 是否同类内部调用？
④ 是否被 final/static 修饰？
⑤ 异常是否被吞？
⑥ 异常类型是否匹配 rollbackFor？
⑦ 数据库引擎是否 InnoDB？
⑧ 是否多数据源未指定 TM？
⑨ 是否被其他切面吞掉异常？
⑩ 是否在 @PostConstruct 里调用？
```

**验证方法**：

```java
// 打开事务日志
logging:
  level:
    org.springframework.transaction: DEBUG
    org.springframework.jdbc.datasource.DataSourceTransactionManager: DEBUG
```

**日志输出**：

```
Creating new transaction with name [com.example.OrderService.create]:
PROPAGATION_REQUIRED, ISOLATION_DEFAULT
Acquired Connection [HikariProxyConnection@xxx] for JDBC transaction
Switching JDBC Connection [...] to manual commit
Initiating transaction commit
Committing JDBC transaction on Connection [...]
Releasing JDBC Connection [...] after transaction
```

**没有这些日志 → 事务没生效**。

### 6.15 坑十五：`timeout` 对 RPC 无效

```java
@Transactional(timeout = 5)
public void a() {
    httpClient.call();   // 耗时 10 秒，不会超时
}
```

**原因**：`timeout` 只作用于 `Statement.setQueryTimeout`。

### 6.16 坑十六：事务提交失败未处理

```yaml
spring:
  transaction:
    rollback-on-commit-failure: true   # 默认 true
```

**场景**：`commit` 时网络断开 → 抛 `TransactionSystemException`。**业务代码可能已返回成功**。

**修复**：**确保 commit 在业务返回前完成**（`@Transactional` 方法返回即 commit，所以没问题）。

---

## 7. 自测

### 概念问

1. `@Transactional` 的底层实现是什么？
2. 一个事务内多个 DAO 怎么共享同一个连接？

### 对比问

3. `REQUIRED` / `REQUIRES_NEW` / `NESTED` 的区别？
4. 声明式事务和编程式事务各适合什么场景？

### 场景问

5. 「`@Transactional` 加了但不回滚」——完整排查步骤。
6. 「订单创建要发 MQ、扣库存、写日志」——事务边界怎么设计？

### 参考答案要点

1. **AOP 代理**（`TransactionInterceptor`）+ `PlatformTransactionManager`（`DataSourceTransactionManager`）。拦截方法 → `getTransaction`（开事务、绑连接）→ 执行 → `commit`/`rollback`。
2. `DataSourceTransactionManager.doBegin()` 把 `Connection` 包成 `ConnectionHolder` 绑定到 `TransactionSynchronizationManager` 的 `ThreadLocal`；DAO 通过 `DataSourceUtils.getConnection()` 从 `ThreadLocal` 取，实现复用。
3. `REQUIRED` 加入已有事务（同一连接）；`REQUIRES_NEW` 挂起当前、新建事务（2 个连接，独立提交）；`NESTED` 用 Savepoint（同一连接，外层回滚会带走内层）。
4. 声明式适合常规业务（简洁）；编程式适合循环内、动态边界、需要精确控制的场景（无失效风险）。
5. ① 开 `logging.level.org.springframework.transaction=DEBUG` 看有无 `Creating new transaction`；② 检查是否同类调用、方法是否 public、类是否被 Spring 管理；③ 检查异常是否被吞、`rollbackFor` 是否匹配；④ 检查表引擎是否 InnoDB；⑤ 检查多数据源 TM。
6. ① 事务内：写订单、扣库存（本地表）、写本地消息表；② `afterCommit`：发 MQ（或用事务消息）；③ 写操作日志用 `REQUIRES_NEW` 独立提交（失败不影响主流程）；④ 不要在事务内做 RPC。

---

## 8. 延伸阅读

- 上一章：MyBatis-Plus 实战
- 下一章：本卷通关与易错点总表
- Spring 官方文档「Transaction Management」
- 《Spring 实战（第 6 版）》第 6 章
- 第 7 卷第 7 章：事务与隔离级别
- 第 9 卷：Web 与 Spring（AOP 原理）

---

**下一章** → [第 9 章 · 本卷通关与易错点总表](09-本卷通关与易错点总表.md)