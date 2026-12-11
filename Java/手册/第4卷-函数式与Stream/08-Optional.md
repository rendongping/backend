# 第 8 章 · Optional

> **一句话结论**：`Optional<T>` 是「可能没有值」的**容器**，用来替代「返回 null」。
> 它的价值在**方法返回值**上——让调用方从类型签名就知道「这里可能没有值」。
> **不要**用它做字段、方法参数、集合元素，也**不要**用 `isPresent() + get()` 写成变相判空。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 函数式接口与 Lambda | 本卷第 1、2 章 |
| 2. Stream 的基本操作 | 本卷第 4、5 章 |
| 3. `NullPointerException` 的常见来源 | 第 1 卷第 6 章 |

---

## 1. 它解决什么问题

### 1.1 null 的问题

```java
public User findById(Long id) {
    // 可能返回 null
}
```

调用方**从签名看不出**会不会返回 null，于是：

- 忘了判空 → NPE
- 到处判空 → 代码被 `if (x != null)` 淹没
- `null` 本身没有语义：是「没找到」还是「出错了」？

### 1.2 Optional 的回答

```java
public Optional<User> findById(Long id) {
    // 返回 Optional.empty() 或 Optional.of(user)
}
```

**类型签名直接表达「可能没有值」**，编译器不会强制，但代码读起来一目了然。

---

## 2. 核心原理

### 2.1 创建

```java
Optional<String> empty = Optional.empty();              // 空
Optional<String> ofValue = Optional.of("abc");          // 非空（传 null 抛 NPE）
Optional<String> ofNullable = Optional.ofNullable(x);   // x 可能为 null
```

| 方法 | 传 null 时 |
|---|---|
| `Optional.of(v)` | **抛 NPE** |
| `Optional.ofNullable(v)` | 返回 `Optional.empty()` |
| `Optional.empty()` | — |

**规则**：不确定是否为 null 时，**永远用 `ofNullable`**。

### 2.2 判断与取值

```java
Optional<User> opt = findById(1L);

// 判断
if (opt.isPresent()) { ... }
if (opt.isEmpty()) { ... }        // JDK 11+

// 取值
User u = opt.get();               // 为空时抛 NoSuchElementException —— 不推荐
User u2 = opt.orElse(defaultUser);              // 为空时返回默认值
User u3 = opt.orElseGet(() -> createUser());    // 为空时调用 Supplier
User u4 = opt.orElseThrow();                    // 为空时抛 NoSuchElementException（JDK 10+）
User u5 = opt.orElseThrow(() -> new BizException("用户不存在"));   // 自定义异常
```

### 2.3 链式转换（推荐）

```java
// map：有值时转换
Optional<String> name = findById(1L).map(User::getName);

// flatMap：转换结果本身是 Optional
Optional<String> city = findById(1L)
        .flatMap(User::getAddress)      // getAddress 返回 Optional<Address>
        .map(Address::getCity);

// filter：有值且满足条件才保留
Optional<User> adult = findById(1L).filter(u -> u.getAge() >= 18);
```

**`map` 与 `flatMap` 的区别**（和 Stream 一样）：

```java
// map：函数返回普通值
Optional<String> s1 = opt.map(User::getName);        // Optional<String>

// flatMap：函数返回 Optional，避免 Optional<Optional<T>>
Optional<String> s2 = opt.flatMap(User::getNameOpt); // 而不是 Optional<Optional<String>>
```

### 2.4 `ifPresent` / `ifPresentOrElse`

```java
// 有值时执行
opt.ifPresent(u -> System.out.println(u.getName()));

// 有值时执行 A，否则执行 B（JDK 9+）
opt.ifPresentOrElse(
        u -> System.out.println("找到：" + u.getName()),
        () -> System.out.println("没找到")
);
```

### 2.5 `or`：为空时换一个 Optional（JDK 9+）

```java
Optional<User> user = findInCache(id)
        .or(() -> findInDb(id))
        .or(() -> findInRemote(id));
```

**这是 `Optional` 最优雅的用法之一**：多级降级查找。

### 2.6 `stream()`：转成 Stream（JDK 9+）

```java
// 把 Optional 列表摊平成有值的元素
List<User> users = ids.stream()
        .map(this::findById)          // Stream<Optional<User>>
        .flatMap(Optional::stream)    // Stream<User>，自动过滤空
        .toList();
```

---

## 3. 正确用法

### 3.1 作为返回值

```java
public Optional<User> findByEmail(String email) {
    return Optional.ofNullable(repository.findByEmail(email));
}
```

### 3.2 链式处理避免嵌套判空

```java
// 传统写法
String city = "unknown";
User u = findById(1L);
if (u != null) {
    Address addr = u.getAddress();
    if (addr != null) {
        String c = addr.getCity();
        if (c != null) {
            city = c;
        }
    }
}

// Optional 写法
String city2 = findById(1L)
        .map(User::getAddress)
        .map(Address::getCity)
        .orElse("unknown");
```

### 3.3 空值时抛业务异常

```java
User user = userRepo.findById(id)
        .orElseThrow(() -> new BizException("用户不存在: " + id));
```

### 3.4 多级降级查找

```java
public Optional<Config> loadConfig(String key) {
    return fromEnv(key)
            .or(() -> fromFile(key))
            .or(() -> fromDefault(key));
}
```

---

## 4. 版本对照

| 功能 | 版本 |
|---|---|
| `Optional` | JDK 8 |
| `ifPresentOrElse`、`or`、`stream` | JDK 9 |
| `orElseThrow()`（无参） | JDK 10 |
| `isEmpty()` | JDK 11 |

---

## 5. 对比与选型

### 5.1 Optional vs null

| | null | Optional |
|---|---|---|
| 类型签名表达能力 | 无 | 有（Optional 表示可能为空） |
| 强制处理 | 否 | 否（但 API 更清晰） |
| 性能 | 无开销 | 有对象创建开销 |
| 适合 | 内部临时变量 | **方法返回值** |

### 5.2 什么时候用 / 不用

| 位置 | 用不用 | 原因 |
|---|---|---|
| 方法返回值（可能没有值） | ✅ 用 | 表达意图 |
| 方法参数 | ❌ 不用 | 增加调用方负担，用重载或 `@Nullable` |
| 字段 | ❌ 不用 | 不可序列化、增加内存 |
| 集合元素 | ❌ 不用 | 用空集合代替，`List<Optional<T>>` 是反模式 |
| 局部变量 | ❌ 不用 | 用普通判空更简单 |

### 5.3 `orElse` vs `orElseGet`

```java
// orElse：无论是否为空，都会执行 createDefault()
User u1 = opt.orElse(createDefault());

// orElseGet：只在为空时才执行
User u2 = opt.orElseGet(() -> createDefault());
```

**如果默认值的创建有代价（查库、new 大对象），必须用 `orElseGet`**。

---

## 6. 常见坑

### 6.1 坑一：`Optional.of(null)`

```java
Optional<String> o = Optional.of(null);   // NullPointerException
```

用 `ofNullable`。

### 6.2 坑二：`isPresent() + get()`

```java
// 反模式：和判空没区别，还多了层包装
if (opt.isPresent()) {
    return opt.get().getName();
}
return "unknown";

// 正确
return opt.map(User::getName).orElse("unknown");
```

### 6.3 坑三：`get()` 不判空直接用

```java
User u = findById(1L).get();   // 为空时 NoSuchElementException
```

用 `orElseThrow(() -> new BizException(...))`，异常信息更清晰。

### 6.4 坑四：`Optional` 做字段

```java
// 反模式：不可序列化、增加内存、Jackson 处理麻烦
public class User {
    private Optional<String> nickname;
}
```

用普通字段 + getter 返回 `Optional`：

```java
public class User {
    private String nickname;
    public Optional<String> getNickname() {
        return Optional.ofNullable(nickname);
    }
}
```

### 6.5 坑五：`Optional` 做集合元素

```java
// 反模式
List<Optional<User>> list = ...;

// 正确：用 flatMap(Optional::stream) 过滤空值后收集
List<User> list = ids.stream().map(this::findById).flatMap(Optional::stream).toList();
```

### 6.6 坑六：`orElse` 里做重操作

```java
// 错误：即使有值也会执行 getDefaultFromDb()
User u = opt.orElse(getDefaultFromDb());

// 正确
User u2 = opt.orElseGet(this::getDefaultFromDb);
```

### 6.7 坑七：`Optional` 嵌套

```java
Optional<Optional<User>> nested = ...;   // 说明用错了 map，应该用 flatMap
```

### 6.8 坑八：`Optional` 里放 null

```java
Optional<String> o = Optional.ofNullable(null);   // 是 empty，不是「有值的 null」
// Optional 内部不允许持有 null
```

---

## 7. 自测

### 概念问

1. `Optional.of`、`Optional.ofNullable`、`Optional.empty()` 有什么区别？
2. `map` 和 `flatMap` 在 `Optional` 里的区别是什么？

### 对比问

3. `orElse` 和 `orElseGet` 有什么区别？什么时候必须用后者？
4. `Optional` 适合用在哪些位置？不适合用在哪些位置？

### 场景问

5. 「根据 id 查用户，查不到抛业务异常」——写出代码。
6. 「从缓存查、查不到查数据库、再查不到查远程」——用 `Optional` 怎么写？

### 参考答案要点

1. `of` 传 null 抛 NPE；`ofNullable` 传 null 返回 empty；`empty` 直接返回空 Optional。
2. `map` 的函数返回普通值，结果是 `Optional<R>`；`flatMap` 的函数返回 `Optional<R>`，避免 `Optional<Optional<R>>`。
3. `orElse` 无论是否为空都会计算默认值；`orElseGet` 只在为空时调用 `Supplier`。默认值创建代价大时必须用 `orElseGet`。
4. 适合方法返回值；不适合字段、参数、集合元素、局部变量。
5. `userRepo.findById(id).orElseThrow(() -> new BizException("用户不存在"))`。
6. `fromCache(id).or(() -> fromDb(id)).or(() -> fromRemote(id))`。

---

## 8. 延伸阅读

- 下一章：JDK 21 语言新特性汇总
- `java.util.Optional` Javadoc
- 《Effective Java》Item 55：谨慎返回 Optional

---

**下一章** → [第 9 章 · JDK 21 语言新特性汇总](09-JDK21语言新特性汇总.md)