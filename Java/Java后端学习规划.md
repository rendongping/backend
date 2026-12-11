# Java 后端 · 纯知识逐周学习计划（v4 · 31 周 · JDK 21 + Spring Boot 3.x）

**前提**：每天 2~3 小时，每周 5~6 天，只学知识不写完整项目。总周期 **31 周（约 7.5 个月）**。

**技术基线（从第 1 周起锚定）**：
- **JDK 21**（LTS）：全程使用，`var` / `Record` / 文本块 / `switch` 模式匹配 / 虚拟线程
- **Spring Boot 3.x**：第 25 周起基线，`jakarta.*` 命名空间
- **MySQL 8.x**、**Redis 7.x**、**MyBatis-Plus 3.5+**

**贯穿要求**：
- 从第 3 周起每天 1 道 LeetCode 简单题（数组/字符串/哈希/链表），算法理论随题讲解，不单独占周
- 每 5 周安排半天「串联复盘」，把已学内容横向连成线，防孤岛

---

## 周次与手册入口

先打开[全书知识图谱](知识图谱.md) 确认依赖，再按下表进入本周内容。每一周都要完成对应章节的自测；专题 A、B 已补齐原先只有规划、没有系统正文的断点。

| 周次 | 本周主题 | 手册入口 |
|---|---|---|
| 1 | 语言入门 | [Java 是什么](手册/第1卷-语言基础/01-Java是什么.md)、[变量与类型](手册/第1卷-语言基础/02-变量与类型.md) |
| 2 | 流程控制 | [流程控制](手册/第1卷-语言基础/04-流程控制.md) |
| 3 | 数组与方法 | [数组](手册/第1卷-语言基础/05-数组.md)、[方法与递归](手册/第1卷-语言基础/06-方法与递归.md) |
| 4 | 面向对象（上） | [类与对象](手册/第2卷-面向对象与常用类/01-类与对象.md)、[封装](手册/第2卷-面向对象与常用类/02-封装与访问控制.md)、[Record](手册/第2卷-面向对象与常用类/08-Record与不可变数据.md) |
| 5 | 面向对象（下） | [继承与多态](手册/第2卷-面向对象与常用类/03-继承与多态.md)、[抽象类与接口](手册/第2卷-面向对象与常用类/04-抽象类与接口.md)、[Object 契约](手册/第2卷-面向对象与常用类/05-Object契约.md) |
| 6 | 常用核心类 | [字符串](手册/第2卷-面向对象与常用类/06-字符串不可变性与常量池.md)、[日期时间](手册/第2卷-面向对象与常用类/09-日期时间API.md)、[BigDecimal](手册/第2卷-面向对象与常用类/10-BigDecimal与金额计算.md) |
| 7 | 集合框架（上） | [集合全景](手册/第3卷-集合与泛型/01-集合全景与选型决策树.md)、[ArrayList/LinkedList](手册/第3卷-集合与泛型/02-ArrayList与LinkedList.md)、[Set](手册/第3卷-集合与泛型/07-Set家族与去重原理.md)、[迭代器](手册/第3卷-集合与泛型/08-迭代器与ConcurrentModificationException.md) |
| 8 | Map 体系 | [HashMap](手册/第3卷-集合与泛型/03-HashMap完全解析.md)、[ConcurrentHashMap](手册/第3卷-集合与泛型/04-ConcurrentHashMap.md)、[LinkedHashMap](手册/第3卷-集合与泛型/05-LinkedHashMap与LRU.md) |
| 9 | 泛型与异常 | [泛型](手册/第3卷-集合与泛型/09-泛型擦除通配符PECS桥接方法.md)、[异常体系](手册/第2卷-面向对象与常用类/11-异常体系与业务异常设计.md) |
| 10 | Lambda / Stream / Optional | [第 4 卷导读](手册/第4卷-函数式与Stream/00-本卷导读.md) |
| 11 | 工程化基础 | [Maven](手册/专题A-工程化与语言进阶/01-Maven与依赖管理.md)、[Git](手册/专题A-工程化与语言进阶/02-Git与团队协作.md)、[测试](手册/专题A-工程化与语言进阶/03-JUnit5与Mockito.md)、[日志规范](手册/专题A-工程化与语言进阶/04-日志与编码规范.md) |
| 12 | Java IO | [IO、NIO 与网络编程：文件与字节/字符流](手册/专题A-工程化与语言进阶/05-Java-IO与NIO.md) |
| 13 | NIO 与网络编程 | [IO、NIO 与网络编程：Channel/Buffer/Selector/Socket](手册/专题A-工程化与语言进阶/05-Java-IO与NIO.md) |
| 14 | 多线程基础 | [并发基础](手册/第5卷-并发编程/01-并发基础与核心概念.md)、[线程生命周期](手册/第5卷-并发编程/02-线程创建与生命周期.md)、[synchronized](手册/第5卷-并发编程/04-synchronized与锁升级.md) |
| 15 | 多线程进阶 | [线程池](手册/第5卷-并发编程/08-线程池完全解析.md)、[并发工具与 CompletableFuture](手册/第5卷-并发编程/09-并发工具类.md)、[ThreadLocal](手册/第5卷-并发编程/11-ThreadLocal.md)、[虚拟线程](手册/第5卷-并发编程/13-虚拟线程.md) |
| 16 | 反射与注解 | [反射、注解、动态代理与 SPI](手册/专题A-工程化与语言进阶/06-反射与注解.md) |
| 17 | 设计模式 | [设计模式与 Spring 前置](手册/专题A-工程化与语言进阶/07-设计模式.md) |
| 18 | JVM 与线上排查 | [第 6 卷导读](手册/第6卷-JVM与性能/00-本卷导读.md) |
| 19 | SQL 与 MySQL（一） | [SQL 基础](手册/专题B-SQL与计算机基础/01-SQL基础.md)、[第 7 卷导读](手册/第7卷-数据库/00-本卷导读.md)、[B+ 树索引](手册/第7卷-数据库/04-B+树索引原理.md) |
| 20 | MySQL（二） | [事务](手册/第7卷-数据库/07-事务与隔离级别.md)、[MVCC](手册/第7卷-数据库/08-MVCC原理.md)、[锁](手册/第7卷-数据库/09-锁与死锁.md)、[三大日志](手册/第7卷-数据库/10-三大日志与两阶段提交.md) |
| 21 | MySQL（三） | [慢查询与分页](手册/第7卷-数据库/11-慢查询优化与分页优化.md)、[复制与分库分表](手册/第7卷-数据库/12-主从复制分库分表与高频实战.md) |
| 22 | 计算机网络 | [计算机网络与一次请求链路](手册/专题B-SQL与计算机基础/02-计算机网络.md) |
| 23 | 操作系统与 Linux | [操作系统、Linux 与部署](手册/专题B-SQL与计算机基础/03-操作系统与Linux.md) |
| 24 | Web / Servlet / HTTP | [HTTP 与 Servlet](手册/第9卷-Web与Spring/01-HTTP协议与Servlet规范.md)、[Tomcat](手册/第9卷-Web与Spring/02-Tomcat架构与请求处理.md) |
| 25 | Spring Core | [IoC 与 Bean 生命周期](手册/第9卷-Web与Spring/03-Spring-IoC容器与Bean生命周期.md)、[依赖注入](手册/第9卷-Web与Spring/04-依赖注入与循环依赖.md)、[AOP](手册/第9卷-Web与Spring/05-AOP原理与代理.md) |
| 26 | Spring 事务与 Security | [事务边界](手册/第9卷-Web与Spring/08-事务边界与全局异常处理.md)、[会话与认证鉴权](手册/第9卷-Web与Spring/13-会话与认证鉴权.md) |
| 27 | Spring MVC 与测试 | [MVC 全链路](手册/第9卷-Web与Spring/06-Spring-MVC请求处理全链路.md)、[参数绑定](手册/第9卷-Web与Spring/07-参数绑定与返回值处理.md)、[统一响应](手册/第9卷-Web与Spring/12-参数校验与统一响应.md)、[测试](手册/专题A-工程化与语言进阶/03-JUnit5与Mockito.md) |
| 28 | Spring Boot 3.x | [自动配置与启动流程](手册/第9卷-Web与Spring/10-Spring-Boot自动配置与启动流程.md)、[日志](手册/专题A-工程化与语言进阶/04-日志与编码规范.md) |
| 29 | Redis 与缓存一致性 | [Redis 数据类型](手册/第10卷-缓存与中间件/01-Redis数据类型与场景.md)、[缓存三大问题](手册/第10卷-缓存与中间件/04-缓存三大问题.md)、[缓存一致性](手册/第10卷-缓存与中间件/05-缓存与数据库一致性.md)、[分布式锁](手册/第10卷-缓存与中间件/06-分布式锁.md) |
| 30 | MyBatis / MyBatis-Plus | [第 8 卷导读](手册/第8卷-持久层JDBC与MyBatis/00-本卷导读.md)、[MyBatis 执行流程](手册/第8卷-持久层JDBC与MyBatis/04-MyBatis架构与执行流程.md)、[MyBatis-Plus](手册/第8卷-持久层JDBC与MyBatis/07-MyBatis-Plus实战.md) |
| 31 | MQ / Nginx / Docker / 微服务与复盘 | [消息队列](手册/第10卷-缓存与中间件/07-消息队列.md)、[Nginx](手册/第10卷-缓存与中间件/08-Nginx.md)、[Docker](手册/第10卷-缓存与中间件/09-Docker.md)、[微服务](手册/第10卷-缓存与中间件/10-微服务概念地图.md)、[全卷通关](手册/第10卷-缓存与中间件/12-本卷通关与易错点总表.md) |

---

## 版本迁移避坑表（务必先看）

学习 JDK 21 + Boot 3.x 会遇到大量旧教程不兼容，提前记住对照：

| 旧写法（Boot 2.x / JDK 8） | 新写法（Boot 3.x / JDK 21） |
|---|---|
| `javax.servlet.*` | `jakarta.servlet.*` |
| `javax.validation.*` | `jakarta.validation.*` |
| `javax.annotation.Resource` | `jakarta.annotation.Resource` |
| `WebSecurityConfigurerAdapter` | 声明 `SecurityFilterChain` Bean |
| `spring.factories` | `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports` |
| `spring.mvc.pathmatch.matching-strategy` 等旧配置 | 已默认调整，需查 3.x 迁移文档 |
| `RestTemplate`（仍可用） | 优先 `RestClient` / `@HttpExchange` 声明式客户端 |
| `@Autowired` 字段注入 | 优先**构造器注入** |

**现实提醒**：大量中小企业仍用 **JDK 8/17 + Boot 2.x**。策略是「**主学 21 + Boot 3.x，同时知道旧版本差异与降级写法**」，面试被问「版本差异」时能答上来是加分项。

---

## 阶段一：Java 基础语法（第 1~9 周）

### 第 1 周 · 语言入门
- JDK / JVM / JRE 三者关系，`javac` 与 `java` 的作用
- **JDK 21 安装与 `java --version` 验证**，了解 LTS 版本策略
- 程序结构：包、类、main 方法、注释规范（JavaDoc）
- 变量与数据类型：8 种基本类型、字面量、类型转换（自动/强制）
- **`var` 局部变量类型推断**（从第一天就用）
- 运算符：算术、比较、逻辑、位运算、三元运算符
- 键盘输入 `Scanner`
- **掌握标准**：能独立解释一段代码每个符号的含义，说清 `int` 与 `Integer` 的区别

### 第 2 周 · 流程控制
- `if / if-else / switch`（**JDK 21 箭头语法 + `switch` 表达式 + `yield`**）
- `for`、`while`、`do-while`、增强 for
- `break / continue / 标签跳转`
- 嵌套循环与常见算法套路（累加、判断素数、九九乘法表）
- **掌握标准**：能手写任意循环逻辑，能用 `switch` 表达式替代冗长 if-else 链

### 第 3 周 · 数组与方法
- 一维数组、二维数组、数组遍历、`Arrays` 工具类
- 数组内存模型（栈与堆、引用传递）
- 方法定义、参数、返回值、方法重载
- 可变参数、递归（阶乘、斐波那契、汉诺塔）
- 值传递 vs 引用传递（重点易错）
- **掌握标准**：能说清数组赋值为什么是引用共享，能手写递归

### 第 4 周 · 面向对象（上）
- 类与对象、成员变量 vs 局部变量
- 构造方法、`this` 关键字
- 封装：`private` + getter/setter
- `static` 成员、静态代码块、代码块执行顺序
- 包与访问权限（`public/protected/默认/private`）
- **`Record` 类型**：定义不可变数据载体、与普通类的区别、紧凑构造器
- **掌握标准**：能画出对象创建时内存分布，能用 `Record` 定义一个 DTO

### 第 5 周 · 面向对象（下）
- 继承、`super`、方法重写（Override）规则
- 多态：向上转型、动态绑定、向下转型与 `instanceof`（**模式匹配写法**）
- `final` 关键字（修饰类/方法/变量）
- 抽象类 vs 接口（JDK 8 默认方法、静态方法、JDK 9 私有方法）
- `Object` 类：`equals`、`hashCode`、`toString`
- **掌握标准**：能解释多态的运行机制，说清抽象类与接口的选择

### 第 6 周 · 常用核心类
- `String`：不可变性、常量池、常用 API、`==` vs `equals`、`intern()`
- `StringBuilder` / `StringBuffer` 区别
- **文本块 `"""`**：写多行 SQL / JSON 字符串
- 包装类、自动装箱拆箱、缓存机制（-128~127）
- `Math`、`Random`、`BigDecimal`（精度问题、`equals` 与 `compareTo` 陷阱）
- 日期时间 API：`LocalDate/LocalDateTime/DateTimeFormatter`
- **掌握标准**：能说清字符串拼接的性能差异，会用 BigDecimal 做金额计算

### 第 7 周 · 集合框架（上）
- 集合体系结构：`Collection` / `Map` 两大分支
- `List`：`ArrayList`（扩容机制）、`LinkedList`、`Vector`
- `Set`：`HashSet`、`LinkedHashSet`、`TreeSet`（`Comparable` / `Comparator`）
- 迭代器 `Iterator`、`for-each` 原理、`ConcurrentModificationException`
- `Collections` 工具类
- **掌握标准**：能说清 ArrayList 与 LinkedList 的底层结构与适用场景

### 第 8 周 · 集合框架（下）· Map 体系
- `Map` 接口与常用方法
- `HashMap` 底层：数组 + 链表 + 红黑树、初始容量与负载因子、扩容机制、hash 扰动函数、树化条件
- `HashMap` 的 put / get 完整流程、JDK 7 与 JDK 8+ 的差异
- `LinkedHashMap`（访问顺序与 LRU 实现）、`TreeMap`、`Hashtable`
- `ConcurrentHashMap`：分段锁 → CAS + synchronized 演进、为什么不允许 null
- **掌握标准**：能完整口述 HashMap put 流程，能手写一个基于 LinkedHashMap 的 LRU

### 第 9 周 · 泛型 + 异常
- 泛型：泛型类 / 泛型方法 / 泛型接口、类型参数命名规范
- 通配符：`? extends T`（上界，只读）、`? super T`（下界，只写）、PECS 原则
- 类型擦除、桥接方法、泛型限制（不能 new 泛型数组、不能基本类型）
- 异常体系：`Throwable` / `Error` / `Exception`、受检 vs 非受检
- `try-catch-finally`（finally 执行时机与 return 覆盖）、`try-with-resources`
- `throw` / `throws`、自定义异常、异常设计最佳实践
- **掌握标准**：能说清类型擦除带来的问题，能正确设计一套业务异常体系

---

## 阶段二：现代特性 + 工程化（第 10~11 周）

### 第 10 周 · Lambda / Stream / Optional
- 函数式接口：`Function`、`Consumer`、`Supplier`、`Predicate`、`BiFunction`
- Lambda 表达式语法、变量捕获（effectively final）
- 方法引用：`类::静态方法`、`对象::实例方法`、`类::实例方法`、`构造器引用`
- Stream：创建、中间操作（`filter/map/flatMap/sorted/distinct/limit/skip`）、终止操作（`collect/forEach/reduce/count/anyMatch`）
- `Collectors`：`toList/toMap/groupingBy/partitioningBy/joining`、下游收集器
- 惰性求值、流不可复用、并行流 `parallelStream` 与注意事项
- `Optional`：`of/ofNullable/map/flatMap/orElse/orElseThrow`、正确使用姿势
- **JDK 21 特性日常化**：`var` 写局部变量、`Record` 定义 DTO、文本块写 SQL、`switch` 模式匹配替代 if-else 链、`instanceof` 模式匹配
- **掌握标准**：能把一个 for 循环集合处理改写成 Stream，能说清 `map` 与 `flatMap` 区别

### 第 11 周 · 工程化基础
- **Maven**：坐标、依赖传递与冲突（最短路径/最先声明）、`scope`、生命周期、插件、多模块结构、`dependencyManagement`
- **Git**：工作区/暂存区/版本库、`add/commit/branch/merge/rebase`、冲突解决、远程仓库、`.gitignore`、`reset` vs `revert`
- **JUnit 5**：`@Test`、断言、`@BeforeEach/@AfterEach`、参数化测试、`@DisplayName`
- **Mockito**：`mock/stub/verify`、`@Mock`、`@InjectMocks`
- **编码规范**：《阿里巴巴 Java 开发手册》通读，命名、注释、集合使用、并发规约
- **日志**：SLF4J 门面 + Logback，日志级别、占位符写法、日志规范
- **掌握标准**：能在 JDK 21 下用 Maven 建项目、读懂任意 `pom.xml`、独立完成分支创建与合并、写单元测试

---

## 阶段三：进阶核心（第 12~19 周）

### 第 12 周 · IO 流
- `File` 类常用操作
- 字节流：`InputStream` / `OutputStream`、`FileInputStream` / `FileOutputStream`
- 字符流：`Reader` / `Writer`、`FileReader` / `FileWriter`
- 缓冲流、转换流（`InputStreamReader`）、打印流、对象流（序列化与 `serialVersionUID`）
- NIO：`Path` / `Files` / `Channel` / `Buffer` / `Selector`、直接内存
- 编码问题：UTF-8 / GBK、乱码成因
- **掌握标准**：能说清字节流与字符流的选择，理解序列化用途与 NIO 与传统 IO 的差异

### 第 13 周 · IO 进阶 + 网络编程
- NIO 深入：`Buffer` 三要素（position/limit/capacity）、`Channel` 类型、`Selector` 多路复用
- 网络编程：`Socket` / `ServerSocket`、TCP 客户端服务端通信、BIO vs NIO vs AIO
- 零拷贝概念、`FileChannel.transferTo`
- **掌握标准**：能说清 BIO/NIO/AIO 的差异，能写出一个基于 NIO 的简易服务端

### 第 14 周 · 多线程基础
- 进程 vs 线程、并发 vs 并行
- 线程创建：`Thread`、`Runnable`、`Callable` + `Future` / `FutureTask`
- 线程生命周期与状态转换、常用方法（`sleep/yield/join/interrupt`）
- 线程安全问题：`synchronized`（方法/代码块、锁升级概念）、`Lock` / `ReentrantLock`
- `volatile` 关键字、可见性、原子性问题
- **掌握标准**：能写出线程安全代码，说清 synchronized 与 volatile 的区别

### 第 15 周 · 多线程进阶（核心中的核心，不压缩）
- 线程池：`ThreadPoolExecutor` 七大参数、任务提交流程、拒绝策略、`Executors` 陷阱、参数如何设置
- 并发工具：`CountDownLatch`、`Semaphore`、`CyclicBarrier`、`ConcurrentHashMap`、`Atomic` 原子类
- `ThreadLocal`：原理（ThreadLocalMap）、内存泄漏成因（弱引用 + `remove()`）
- JMM 内存模型、`happens-before` 原则、指令重排、内存屏障
- 死锁：四个必要条件、成因、排查与避免
- **JDK 21 虚拟线程**：`Thread.ofVirtual()`、与平台线程/线程池对比、适用场景（IO 密集）、`StructuredTaskScope` 概念
- **IO 模型**：阻塞 IO、非阻塞 IO、IO 多路复用（select/poll/epoll）、信号驱动、异步 IO
- **掌握标准**：能说清线程池工作流程与参数设置；能讲清 ThreadLocal 内存泄漏；能说清虚拟线程与线程池的关系与选型；能说清 epoll 相比 select 的优势

### 第 16 周 · 反射 + 注解
- 反射：`Class` 对象四种获取方式、构造/方法/字段操作、`setAccessible`、泛型擦除下的反射
- 反射应用场景与性能代价、`MethodHandle` 概念
- 注解：内置注解、元注解（`@Retention/@Target/@Documented/@Inherited/@Repeatable`）、自定义注解
- 注解处理器概念、运行时注解解析（反射读取）
- **掌握标准**：能用反射调用私有方法并读取注解，能自定义一个运行时注解并用反射解析

### 第 17 周 · 设计模式（4 个核心）
- **单例**：饿汉、懒汉、双重检查锁、静态内部类、枚举（推荐）
- **策略**：与 if-else 重构、Spring 中的策略注入
- **代理**（必须讲透）：静态代理、JDK 动态代理（`InvocationHandler`）、CGLIB 代理、两者区别 —— **这是 Spring AOP 的唯一前置**
- **模板方法**：抽象类骨架 + 钩子方法
- 了解即可：工厂、建造者、观察者、责任链、适配器
- **掌握标准**：能手写双重检查锁单例与 JDK 动态代理，能说出 Spring 用到了哪些模式

### 第 18 周 · JVM + 线上问题排查
- JVM 内存结构：堆、虚拟机栈、本地方法栈、方法区/元空间、程序计数器、直接内存
- 对象创建过程、对象内存布局（对象头/Mark Word）、逃逸分析、指针压缩
- 类加载机制：加载/验证/准备/解析/初始化、类加载器、双亲委派模型、打破双亲委派（SPI/Tomcat）
- 垃圾回收：可达性分析、GC Roots、GC 算法（标记清除/复制/标记整理/分代）、分代收集
- 常见收集器：Serial / Parallel / CMS / G1 / ZGC（重点 G1、了解 ZGC）
- 内存溢出与泄漏：各类 `OutOfMemoryError` 场景
- **线上问题排查专项**（半天）：
  - CPU 100%：`top -Hp` → `jstack` → 定位线程
  - 死锁：`jstack` 找 `Found one Java-level deadlock`
  - OOM：`-XX:+HeapDumpOnOutOfMemoryError` + MAT 分析
  - 工具：`jps/jstat/jmap/jstack/jinfo/jcmd`、`arthas` 概念
- 常用参数：`-Xms/-Xmx/-Xmn/-XX:MetaspaceSize/-XX:+HeapDumpOnOutOfMemoryError`
- **掌握标准**：能画出 JVM 内存模型，能说清对象创建到回收全过程，能说出 CPU 100%/OOM/死锁的完整排查步骤

### 第 19 周 · MySQL（一）· 数据库设计 + 索引
- 数据类型与选型（`INT` vs `BIGINT`、`DECIMAL`、`DATETIME` vs `TIMESTAMP`）、字符集（utf8mb4）、`NULL` 的坑
- DDL / DML / DQL：`SELECT`、`JOIN`（内/左/右/自连接）、`GROUP BY` / `HAVING`、子查询、`UNION`
- 函数：字符串、日期、聚合、窗口函数（了解）
- **数据库设计**：三大范式与反范式、ER 图、主键/外键策略、字段设计原则、命名规范、索引规划
- **索引**：B+ 树结构（为什么不用 B 树/哈希/跳表）、聚簇索引 vs 二级索引、回表、覆盖索引、最左前缀原则
- **索引失效 6 大场景**：隐式类型转换、函数/运算、`LIKE '%x'`、`OR` 混用、联合索引跳过最左列、优化器成本估算放弃索引
- `EXPLAIN` 执行计划：`type`/`key`/`rows`/`Extra` 各字段含义与合格标准
- **掌握标准**：能设计一张符合规范的业务表；能解释「有索引却不走」的 6 种原因；能读懂 `EXPLAIN` 并判断是否合格

---

## 阶段四：数据库与并发深挖（第 20~23 周）

### 第 20 周 · MySQL（二）· 事务 + MVCC + 锁
- 事务：ACID、隔离级别（读未提交/读已提交/可重复读/串行化）、脏读/不可重复读/幻读
- **MVCC**：`undo log` 版本链、`ReadView` 结构、快照读 vs 当前读、RR 与 RC 的差异在哪一步
- **锁**：表锁/行锁、共享锁/排他锁、意向锁、记录锁/间隙锁/临键锁、插入意向锁
- 为什么 RC 没有间隙锁、RR 下间隙锁解决什么问题
- **死锁**：成因、`show engine innodb status` 排查、避免策略
- 日志：`redo log`、`undo log`、`binlog` 的区别与作用、两阶段提交
- **掌握标准**：能说清 MVCC 如何实现可重复读；能说清 RR 与 RC 在加锁上的差异；能独立排查一次死锁

### 第 21 周 · MySQL（三）· 优化 + 实战排查
- 优化器原理：成本估算、统计信息、`ANALYZE TABLE`
- 慢查询：开启慢日志、`mysqldumpslow` / `pt-query-digest`、定位与改写
- 分页优化（深分页 `LIMIT 100000, 10` 的三种解法）、`COUNT` 优化
- 大表优化：分区、归档、读写分离、分库分表概念（`ShardingSphere`）
- 主从复制原理、延迟成因
- 高频实战题：超卖问题、库存扣减、乐观锁 vs 悲观锁、唯一索引防重
- **掌握标准**：能给出一次慢查询的完整优化路径；能说清深分页为什么慢并给出 3 种解法

### 第 22 周 · 计算机网络
- OSI 七层 vs TCP/IP 四层、各层职责与常见协议
- TCP：三次握手、四次挥手、为什么是三次/四次、`TIME_WAIT`、`CLOSE_WAIT`
- TCP 可靠传输：确认应答、超时重传、滑动窗口、流量控制、拥塞控制（慢启动/拥塞避免/快重传/快恢复）
- TCP vs UDP、粘包拆包
- HTTP/1.1 vs HTTP/2 vs HTTP/3、HTTPS 与 TLS 握手、对称与非对称加密、证书链
- DNS 解析过程、CDN 概念、跨域（同源策略、CORS 预检）
- **掌握标准**：能完整讲清一次浏览器输入 URL 到页面渲染的全过程

### 第 23 周 · 操作系统 + Linux + 部署实操
- **OS**：进程与线程区别、进程状态与切换、CPU 调度算法、上下文切换开销
- 内存管理：虚拟内存、分页与分段、页面置换算法（LRU/CLOCK）、缺页中断
- 用户态与内核态、系统调用、零拷贝
- **Linux**：文件与目录操作（`ls/cd/cp/mv/rm/find`）、权限（`chmod/chown`）、管道与重定向
- 进程（`ps/top/kill/nohup`）、网络（`netstat/curl/ss/telnet`）、日志查看（`tail -f/grep/less/awk/sed`）
- `vim` 基础、`ssh` 与 `scp`、`tar` 压缩解压
- **部署实操**：`java -jar` 运行、`nohup` 后台运行、`systemctl` 服务配置、日志切割（logrotate）
- **掌握标准**：能说清进程与线程在 OS 层面的区别；能独立在 Linux 上启动并排查一个 jar 服务

---

## 阶段五：Web 与 Spring 全家桶（第 24~28 周）

### 第 24 周 · Web 基础 + Servlet/Tomcat（压缩）+ HTTP 实践
- BS/CS 架构、Web 服务器与容器概念
- **Servlet**（了解即可）：生命周期、请求转发 vs 重定向
- **Tomcat**（了解即可）：Connector 与 Container 概念，不深究内部流转
- **`Filter`（过滤器链）与 `Listener`**（重点，Spring Security 的基础）
- **`Filter` vs `Interceptor` vs AOP 三者对比**（必考）
- HTTP 报文结构、方法（GET/POST/PUT/DELETE）、状态码分类、常见请求头/响应头、`Content-Type`
- Cookie 与 Session 原理与区别、分布式 Session 问题
- `Token` / `JWT` 认证机制、无状态认证
- RESTful 设计规范、接口幂等性
- **掌握标准**：能画出一次 HTTP 请求从 Tomcat 到 Servlet 的完整链路；能说清 Filter/Interceptor/AOP 的执行顺序与差异

### 第 25 周 · Spring Core（Boot 3.x 基线）
- Spring 是什么、解决了什么问题、模块划分
- IoC 容器、Bean 定义与获取、依赖注入（**优先构造器注入**）、循环依赖与三级缓存
- Bean 作用域（singleton/prototype/request/session）、Bean 生命周期（完整流程）
- 注解驱动：`@Component`、`@Autowired`、`@Qualifier`、`@Configuration`、`@Bean`、`@Import`、`@Conditional`
- AOP：切面、切点表达式、五种通知类型、代理机制（JDK 动态代理 vs CGLIB）
- **掌握标准**：能说清 Bean 从创建到销毁全过程，能手写一个切面，能讲清循环依赖如何解决

### 第 26 周 · Spring 事务 + Security
- **事务管理**：`@Transactional` 原理（AOP 代理）、`rollbackFor`、传播行为（7 种，重点 `REQUIRED` / `REQUIRES_NEW` / `NESTED`）、隔离级别
- **事务失效 6 种场景**：非 public、自调用、异常被吞、非受检异常、多线程、数据库引擎不支持
- **Spring Security 6.x**：`SecurityFilterChain` Bean 配置、认证流程、`UserDetailsService`、BCrypt、过滤器链
- **授权模型**：RBAC 概念、`@PreAuthorize`、JWT 集成方案
- **安全防护**：SQL 注入、XSS、CSRF、越权访问
- **掌握标准**：能列举事务失效的 6 种场景；能说清一个请求如何经过 Security 过滤器链

### 第 27 周 · Spring MVC（含接口设计实践）
- MVC 架构与 `DispatcherServlet` 请求处理流程（九大组件概念）
- 控制器：`@Controller` / `@RestController`、`@RequestMapping` 系列、`@ResponseBody`
- 参数绑定：`@RequestParam`、`@PathVariable`、`@RequestBody`、`@RequestHeader`、日期格式化
- **JSON 序列化（Jackson）**：`ObjectMapper`、`@JsonProperty`、`@JsonFormat`、`@JsonIgnore`、`@JsonInclude`、BigDecimal 精度处理
- **分层规范**：Entity / DTO / VO / BO 的区别与转换、`BeanUtils`、**避免 Entity 直接暴露给前端**
- **接口设计规范**：统一返回体 `Result<T>`、统一错误码、分页设计（`PageQuery` / `PageResult`）、接口幂等、限流概念
- 全局异常处理 `@ControllerAdvice` + `@ExceptionHandler`；**Boot 3.x `ProblemDetail` 标准错误响应**
- 拦截器 `HandlerInterceptor` vs 过滤器 `Filter` vs AOP
- 参数校验 `@Valid` + JSR-303（`jakarta.validation`）、分组校验
- 文件上传下载
- **Spring 测试**：`@SpringBootTest`、`MockMvc`、`@WebMvcTest`、`@MockBean`
- **掌握标准**：能画出一次请求从进入到返回的完整链路；能设计一套规范的分层与统一返回体

### 第 28 周 · Spring Boot 3.x
- 优势、起步依赖、自动配置原理（`@SpringBootApplication` 拆解、**`AutoConfiguration.imports`**、条件注解）
- 配置文件：`application.yml`、多环境 profile、`@Value` / `@ConfigurationProperties`、配置优先级与加载顺序
- 日志框架 Logback 配置与日志规范
- 静态资源、跨域处理（CORS）
- 定时任务 `@Scheduled`、异步 `@Async`、事件机制 `ApplicationEvent`
- **Boot 3.x 新特性**：`RestClient` / `@HttpExchange` 声明式客户端、Observability（Micrometer + Tracing）、GraalVM 原生镜像概念
- 打包部署（jar 内嵌 Tomcat）、Actuator 监控
- **掌握标准**：能解释自动配置如何生效；能说清 starter 的组成结构；能说出 Boot 3.x 相对 2.x 的主要变化

---

## 阶段六：缓存、持久层与中间件（第 29~31 周）

### 第 29 周 · Redis + 缓存与数据库一致性专项
- Redis 是什么、为什么用、五种基本数据类型及应用场景（String/Hash/List/Set/ZSet）
- 高级结构：Bitmap、HyperLogLog、GEO、Stream（了解）
- 持久化：RDB / AOF 及混合持久化
- 过期策略、内存淘汰策略（8 种）
- 缓存三大问题：穿透（布隆过滤器/空值缓存）、击穿（互斥锁/逻辑过期）、雪崩（过期时间打散）
- **缓存与数据库一致性专项**（结合第 20 周事务知识）：
  - 三种模式：Cache Aside / Read-Through / Write-Behind
  - 更新数据库后**删缓存还是更新缓存**？为什么是删除
  - 延迟双删解决什么问题、**解决不了什么**
  - 先删缓存后更新库 vs 先更新库后删缓存，各自的并发问题
  - Canal 订阅 binlog 方案
- Spring Data Redis / `RedisTemplate` 使用、序列化问题
- 分布式锁：`SETNX`、Redisson、锁续期（看门狗）、锁误删问题、RedLock 争议
- **掌握标准**：能针对具体场景说明缓存方案选型；能完整讲清一次「更新数据」的缓存处理流程与并发风险

### 第 30 周 · MyBatis / MyBatis-Plus
- ORM 思想、MyBatis 架构与执行流程
- 映射文件：`resultMap`（一对一/一对多/多对多）、动态 SQL（`if/choose/foreach/where/set/trim`）
- 注解开发、`#{}` vs `${}`（SQL 注入原理）
- 一级/二级缓存、延迟加载、插件机制（拦截器）
- MyBatis-Plus：`BaseMapper`、条件构造器 `QueryWrapper/LambdaQueryWrapper`、分页插件、逻辑删除、自动填充、乐观锁、代码生成器
- **掌握标准**：能说清 `#{}` 防注入原理；能用条件构造器写出复杂查询；能写出一对多映射

### 第 31 周 · 消息队列 + Nginx + Docker + 微服务概念 + 全面复盘
- **RabbitMQ**：核心概念（交换机/队列/路由键/绑定）、四种交换机类型、应用场景（解耦/异步/削峰）
- 消息可靠性：生产者确认、持久化、消费者手动 ACK、死信队列、消息积压、幂等消费
- **Nginx**：反向代理、负载均衡策略、动静分离、常见配置
- **Docker**：镜像/容器/仓库、`Dockerfile` 基础、容器网络、`docker-compose` 概念
- **接口文档**：Swagger / Knife4j
- **微服务概念地图**（只建概念，不深入组件）：Spring Cloud 组件定位（注册中心 Nacos、网关 Gateway、配置中心、熔断 Sentinel、远程调用 Feign）、服务拆分原则、CAP 定理、BASE、分布式 ID、分布式事务方案（2PC/TCC/消息最终一致）
- **全面复盘**（重点）：
  - Java 基础：集合（HashMap/ConcurrentHashMap）、多线程（线程池/JMM/锁/虚拟线程）、JVM（内存/GC/类加载）、IO/NIO、String、泛型
  - 框架原理：Spring IoC/AOP、Bean 生命周期、循环依赖、Boot 自动配置、`@Transactional` 失效、Spring MVC 流程
  - 数据库：索引原理与优化、事务隔离、MVCC、锁、慢查询、分库分表
  - 网络与 OS：TCP 握手挥手、HTTP/HTTPS、跨域、进程线程、IO 模型
  - 中间件：Redis 缓存与分布式锁、MQ 可靠性
  - 算法与设计模式回顾
- **掌握标准**：能对上述每个主题做 3 分钟口头讲解，形成自己的知识脑图

---

## 进度总览

| 阶段 | 周次 | 主题 |
|---|---|---|
| 一、基础语法 | 1~9 周 | 语法 → OOP → 常用类 → 集合 → Map 体系 → 泛型/异常 |
| 二、现代特性 + 工程化 | 10~11 周 | Lambda/Stream + JDK 21 特性 → Maven/Git/JUnit |
| 三、进阶核心 | 12~19 周 | IO ×2 → 多线程 ×2 → 反射/注解 → 设计模式 → JVM → MySQL（一） |
| 四、数据库与并发深挖 | 20~23 周 | MySQL（二）事务MVCC锁 → MySQL（三）优化 → 网络 → OS/Linux |
| 五、Web 与 Spring | 24~28 周 | Servlet/HTTP → Spring Core → 事务/Security → MVC → Boot 3.x |
| 六、缓存/持久层/中间件 | 29~31 周 | Redis+一致性 → MyBatis → MQ/Nginx/Docker/微服务/复盘 |

## 双轨投递检查点（关键）

| 节点 | 状态 | 可投递岗位 |
|---|---|---|
| **第 19 周末** | Java + JVM + 并发 + MySQL 索引通关 | 可开始看 JD、感受市场，不建议投 |
| **第 23 周末** | 加 MySQL 事务/锁/优化 + 网络 + OS | **可投初级/实习岗**，边投边学 |
| **第 28 周末** | Spring 全家桶通关 | **可投正式后端岗** |
| **第 29~31 周** | 边面试边补短板 | 冲刺期，不是「学完才投」 |

> **原则**：不要等 31 周全部学完才投简历。第 23 周起就可以投，面试反馈是最好的学习指南。

## 高权重板块 · 面试必答问题清单（验收标准）

### 并发（第 14~15 周）
- 线程池七大参数？任务提交后线程池的处理流程？
- 线程池参数怎么设置？CPU 密集 vs IO 密集
- `Executors` 为什么被阿里规约禁用？
- `synchronized` 与 `ReentrantLock` 区别？锁升级过程？
- `volatile` 保证什么、不保证什么？
- JMM 与 `happens-before` 是什么？
- `ThreadLocal` 为什么会内存泄漏？怎么避免？
- 死锁的四个必要条件？如何排查？
- **虚拟线程和线程池是什么关系？什么场景用虚拟线程？**

### JVM（第 18 周）
- JVM 内存区域划分？哪些线程私有？
- 对象创建过程？对象在内存中的布局？
- 双亲委派模型？为什么需要？如何打破？
- 如何判断对象可回收？GC Roots 有哪些？
- G1 与 CMS 的区别？为什么 G1 更适合大堆？
- OOM 有哪几种？分别什么原因？
- CPU 100% 怎么排查？完整命令链是什么？

### MySQL（第 19~21 周）
- 为什么 InnoDB 用 B+ 树不用 B 树/哈希/跳表？
- 聚簇索引与二级索引的区别？什么是回表？
- 一条 SQL 有索引却不走，列举 6 种原因
- `EXPLAIN` 里 `type` 各值含义？什么算合格？
- MVCC 的 ReadView 何时创建？RR 与 RC 差异在哪一步？
- 间隙锁在 RR 下解决什么问题？为什么 RC 没有？
- 死锁怎么排查？`show engine innodb status` 看什么？
- 深分页 `LIMIT 1000000,10` 为什么慢？三种解法
- 如何防止超卖？乐观锁 vs 悲观锁

### Redis（第 29 周）
- 五种数据类型及典型使用场景
- RDB 与 AOF 的区别？如何选？
- 内存淘汰策略有哪些？默认是哪个？
- 缓存穿透/击穿/雪崩分别是什么？怎么解决？
- 更新数据时，删缓存还是更新缓存？为什么？
- 延迟双删解决什么问题？还有哪些坑？
- 如何用 Redis 实现分布式锁？有哪些坑？
- 缓存与数据库如何保证最终一致？

### Spring（第 25~28 周）
- 什么是 IoC 和 DI？有什么好处？
- Bean 的生命周期完整流程？
- Spring 如何解决循环依赖？三级缓存分别存什么？
- AOP 的实现原理？JDK 动态代理与 CGLIB 区别？
- `@Transactional` 为什么会失效？列举 6 种场景
- 事务传播行为有哪些？`REQUIRED` 与 `REQUIRES_NEW` 区别？
- Spring Boot 自动配置原理？
- Spring MVC 一次请求的完整流程？
- **Boot 3.x 相对 2.x 有哪些主要变化？**

## 串联复盘节点（每 5 周半天）

| 节点 | 串联内容 |
|---|---|
| 第 5 周末 | 语法 → OOP → 内存模型 |
| 第 10 周末 | 集合 → 泛型 → Stream 三者关系 |
| 第 15 周末 | 多线程 → 集合线程安全 → JMM → 虚拟线程 |
| 第 20 周末 | IO → NIO → 多线程 → 数据库事务/MVCC |
| 第 25 周末 | 反射/注解/代理 → Spring IoC/AOP/事务 |
| 第 31 周末 | 全栈串联：一次请求从浏览器到数据库再到返回 |

## 学习方式建议

1. **每周节奏**：前 2 天通读概念 → 中间 2~3 天手敲验证 → 周末画思维导图复盘
2. **每阶段结束**：不看资料默写该阶段知识框架，缺口即薄弱点
3. **不要跳周**：第 8 周（HashMap）、第 15 周（多线程进阶）、第 20 周（MVCC）、第 25 周（Spring IoC）是最容易卡住的地方，卡住就多花一周
4. **「掌握标准」+「面试问题清单」当自测题**：说不出来就是没学会，回去补
5. **算法贯穿**：第 3 周起每天 1 题，累计约 170 题，算法理论随题讲解
6. **预留缓冲**：31 周已含弹性，若某周超期，优先压缩第 24 周（Servlet/Tomcat 原理）和第 31 周（微服务组件细节）
7. **版本策略**：主学 JDK 21 + Boot 3.x，同时了解 JDK 8/17 + Boot 2.x 的差异与降级写法