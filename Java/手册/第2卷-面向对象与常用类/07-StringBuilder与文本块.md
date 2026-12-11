# 第 7 章 · `StringBuilder` 与文本块

> **一句话结论**：`StringBuilder` 是**可变的字符序列**，内部一个 `byte[]`（JDK 9+），
> `append` 只在容量不够时才扩容（`oldCapacity * 2 + 2`），所以**循环拼接是 O(n)**，不是 O(n²)。
> 文本块（`"""`，JDK 15+）解决的是**多行字符串的可读性**——它不改变运行时行为，只改变源码写法。
> 两个最容易踩的坑：**`StringBuilder` 的 `equals` 是引用比较**、**文本块的「附随缩进」规则**。

---

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `String` 为什么不可变？ | 第 6 章 2.1 |
| 2. `String` 拼接为什么是 O(n²)？ | 第 6 章 1.3 |
| 3. 数组扩容是怎么做的？ | 第 1 卷第 5 章 |

---

## 1. 它解决什么问题

### 1.1 `String` 拼接的 O(n²) 问题

```java
String result = "";
for (int i = 0; i < 10000; i++) {
    result += i;
}
```

**每次 `+=` 的展开**（JDK 8）：

```java
result = new StringBuilder()
    .append(result)      // ① 拷贝已有全部内容
    .append(i)           // ② 追加新内容
    .toString();         // ③ 创建新 String
```

**总拷贝量**：

```
i=0:  拷贝 0 个字符
i=1:  拷贝 1 个
i=2:  拷贝 2 个
...
i=9999: 拷贝约 38890 个

总计 ≈ 38890² / 2 ≈ 7.5 亿字符
```

**这就是 O(n²)**——每次循环都从头复制一遍。

### 1.2 `StringBuilder` 怎么解决

```java
StringBuilder sb = new StringBuilder();
for (int i = 0; i < 10000; i++) {
    sb.append(i);        // 只在容量不够时扩容
}
String result = sb.toString();    // 最后一次拷贝
```

**过程**：

```
初始：byte[16]（默认容量），count = 0
append("0")   → byte[16] 里放 '0'，count = 1
append("1")   → 放 '1'，count = 2
...
append(...)   → count = 16 满了 → 扩容到 34（16*2+2）→ 拷贝 16 个
...
```

**总拷贝量**：`16 + 34 + 70 + ... + 38890 ≈ 7.8 万字符`（约 2n）。

**这就是 O(n)**。

### 1.3 文本块解决什么

```java
// ❌ JDK 15 之前：拼接或转义，可读性极差
String json = "{\n" +
              "  \"name\": \"张三\",\n" +
              "  \"age\": 25\n" +
              "}";

String sql = "SELECT id, name, email\n" +
             "FROM users\n" +
             "WHERE age > 18\n" +
             "ORDER BY id";

String html = "<div class=\"card\">\n" +
              "  <h1>标题</h1>\n" +
              "</div>";
```

```java
// ✅ JDK 15+：文本块
String json = """
        {
          "name": "张三",
          "age": 25
        }
        """;

String sql = """
        SELECT id, name, email
        FROM users
        WHERE age > 18
        ORDER BY id
        """;
```

**收益**：

1. **不用转义 `"`**（文本块里 `"` 直接写）
2. **不用 `\n`**（换行就是换行）
3. **缩进自动处理**（附随缩进，见 2.6）
4. **源码即所见**

---

## 2. 核心原理

### 2.1 `StringBuilder` 的内部结构

```java
public final class StringBuilder extends AbstractStringBuilder
        implements java.io.Serializable, Comparable<StringBuilder>, CharSequence {

    // 继承自 AbstractStringBuilder
    // byte[] value;      // 存储字符（JDK 9+）
    // byte coder;        // LATIN1 或 UTF16
    // int count;         // 已用长度
}
```

**`AbstractStringBuilder` 的核心字段**：

```java
abstract class AbstractStringBuilder implements Appendable, CharSequence {
    byte[] value;       // 字符缓冲（JDK 9+，之前是 char[]）
    byte coder;         // 编码标志
    int count;          // 实际字符数（不是 value.length！）
}
```

**关键区分**：

| 字段 | 含义 |
|---|---|
| `value.length` | **容量**（能放多少） |
| `count` | **长度**（已放多少） |
| `capacity()` | 返回 `value.length` |
| `length()` | 返回 `count` |

```java
StringBuilder sb = new StringBuilder();       // capacity = 16, length = 0
sb.append("hello");                           // capacity = 16, length = 5
sb.append(" world, this is a long string");   // capacity 扩到 34 或更大
```

### 2.2 扩容机制

**`append` 的核心逻辑**：

```java
public AbstractStringBuilder append(String str) {
    if (str == null) return appendNull();
    int len = str.length();
    ensureCapacityInternal(count + len);      // ① 确保容量
    putStringAt(count, str);                  // ② 拷贝
    count += len;                             // ③ 更新长度
    return this;
}
```

**`ensureCapacityInternal`**：

```java
private void ensureCapacityInternal(int minimumCapacity) {
    int oldCapacity = value.length >> coder;      // 当前容量（字符数）
    if (minimumCapacity - oldCapacity > 0) {
        value = Arrays.copyOf(value, newCapacity(minimumCapacity) << coder);
    }
}
```

**`newCapacity`（扩容策略）**：

```java
private int newCapacity(int minCapacity) {
    int oldCapacity = value.length >> coder;
    int newCapacity = (oldCapacity << 1) + 2;     // ← 2 倍 + 2
    if (newCapacity - minCapacity < 0) {
        newCapacity = minCapacity;                // 需要更多就直接给
    }
    if (newCapacity - MAX_ARRAY_SIZE > 0) {
        // 处理溢出，最大 Integer.MAX_VALUE - 8
    }
    return newCapacity;
}
```

**扩容公式**：`newCapacity = oldCapacity * 2 + 2`

**为什么 +2**：

- 避免 `oldCapacity = 0` 时扩容后还是 0
- 小容量时增长更快（16 → 34 → 70）

**扩容代价**：`Arrays.copyOf` 要**复制全部已有内容**。

**扩容序列**（默认容量 16）：

```
16 → 34 → 70 → 142 → 286 → 574 → 1150 → ...
```

**每次都是上一次的 2 倍多**，所以**总拷贝量 ≈ 2n**，均摊 O(1)。

### 2.3 为什么 `StringBuilder` 不是线程安全的

```java
StringBuilder sb = new StringBuilder();

// 线程 A
sb.append("A");

// 线程 B
sb.append("B");
```

**`append` 内部三步**：

```java
ensureCapacityInternal(count + len);   // ① 可能扩容
putStringAt(count, str);               // ② 写数组
count += len;                          // ③ 更新 count
```

**并发问题**：

1. **`count` 竞态**：两个线程同时读到 `count = 5`，都从索引 5 开始写 → 一个覆盖另一个
2. **扩容竞态**：A 正在 `Arrays.copyOf`，B 还在往旧数组写 → 数据丢失
3. **`count` 不可见**：B 看不到 A 的更新（无 `volatile`）

**结果**：数据错乱、`ArrayIndexOutOfBoundsException`、甚至死循环（老版本）。

**`StringBuffer` 的解法**：所有方法加 `synchronized`。

```java
public synchronized StringBuffer append(String str) {
    toStringCache = null;
    super.append(str);
    return this;
}
```

**但锁粒度太大**，性能差。

**正确的多线程做法**：

```java
// ✅ 每个线程用局部 StringBuilder（栈封闭）
List<Callable<String>> tasks = IntStream.range(0, 10)
    .mapToObj(i -> (Callable<String>) () -> {
        StringBuilder sb = new StringBuilder();    // 局部变量
        for (int j = 0; j < 1000; j++) sb.append(i).append('-').append(j);
        return sb.toString();
    })
    .toList();

List<String> results = executor.invokeAll(tasks).stream()
    .map(f -> { try { return f.get(); } catch (Exception e) { throw new RuntimeException(e); } })
    .toList();

String merged = String.join("\n", results);    // 最后合并
```

### 2.4 `StringBuilder` 的常用方法

#### 追加（`append`）

```java
StringBuilder sb = new StringBuilder();

// 所有基础类型
sb.append(42);              // int
sb.append(3.14);            // double
sb.append('c');             // char
sb.append(true);            // boolean
sb.append(100L);            // long

// 引用类型（调 toString）
sb.append("str");
sb.append(new Object());    // "java.lang.Object@1b6d3586"
sb.append((String) null);   // "null"（不会 NPE！）

// 数组（JDK 没有 append(char[])，但可以）
sb.append(new char[]{'a', 'b'});      // "ab"
sb.append(new char[]{'a', 'b'}, 0, 1); // "a"（偏移 + 长度）

// CharSequence
sb.append(new StringBuilder("x"));

// 链式调用
sb.append("a").append("b").append("c");
```

**`append(null)` 的行为**：

```java
sb.append((String) null);      // 追加 "null" 四个字符
sb.append((Object) null);      // 追加 "null"
sb.append((char[]) null);      // 💥 NPE（数组没有 null 处理）
```

#### 插入（`insert`）

```java
StringBuilder sb = new StringBuilder("HelloWorld");
sb.insert(5, " ");                  // "Hello World"
sb.insert(0, ">> ");                // ">> Hello World"
sb.insert(sb.length(), " <<");      // ">> Hello World <<"
```

**`insert` 的代价**：需要**移动后面的所有字符**（`System.arraycopy`），O(n)。

**规则**：**频繁 `insert` 到头部是反模式**（每次 O(n)）。用 `LinkedList` 或先收集再反转。

#### 删除（`delete` / `deleteCharAt`）

```java
StringBuilder sb = new StringBuilder("Hello World");
sb.delete(5, 6);                    // "HelloWorld"（删除索引 5，左闭右开）
sb.deleteCharAt(0);                 // "elloWorld"

// 清空
sb.setLength(0);                    // ✅ 推荐（保留容量，可复用）
sb.delete(0, sb.length());          // ✅ 也行
sb = new StringBuilder();           // ⚠️ 丢弃容量，重新分配
```

**`setLength(0)` 是最优的清空方式**：容量保留，下次 `append` 不用扩容。

```java
// ✅ 复用缓冲区（高频场景）
StringBuilder sb = new StringBuilder(1024);
for (Batch batch : batches) {
    sb.setLength(0);                // 清空，容量不变
    for (Item item : batch) sb.append(item).append(',');
    process(sb.toString());
}
```

#### 替换（`replace` / `setCharAt`）

```java
StringBuilder sb = new StringBuilder("Hello World");
sb.replace(6, 11, "Java");          // "Hello Java"（左闭右开）
sb.setCharAt(0, 'h');               // "hello Java"
```

#### 反转（`reverse`）

```java
new StringBuilder("abc").reverse().toString();    // "cba"

// 判断回文
String s = "abcba";
boolean isPalindrome = s.contentEquals(new StringBuilder(s).reverse());
```

**`reverse` 对代理对（surrogate pair）的处理**：

```java
// emoji 是 2 个 char（代理对）
new StringBuilder("😀😁").reverse().toString();
// JDK 会正确处理代理对，输出 "😁😀"（不是乱码）
```

#### 查找（`indexOf` / `lastIndexOf`）

```java
StringBuilder sb = new StringBuilder("Hello World");
sb.indexOf("o");            // 4
sb.indexOf("o", 5);         // 7
sb.lastIndexOf("o");        // 7
sb.indexOf("xyz");          // -1
```

#### 截取（`substring`）

```java
sb.substring(6);            // "World"（返回 String，不是 StringBuilder）
sb.substring(0, 5);         // "Hello"
```

**注意**：`substring` 返回 **`String`**，不是 `StringBuilder`。

#### 转换为 `String`

```java
String s = sb.toString();
```

**`toString()` 的实现**：

```java
public String toString() {
    // JDK 9+
    return isLatin1() ? StringLatin1.newString(value, 0, count)
                      : StringUTF16.newString(value, 0, count);
}
```

**注意**：`toString()` **每次都会创建新 `String`**（复制数组）。**不要在循环里反复调用**。

```java
// ❌ 每次循环都创建新 String
for (int i = 0; i < sb.length(); i++) {
    if (sb.toString().charAt(i) == 'x') { }    // O(n²)
}

// ✅ 用 charAt
for (int i = 0; i < sb.length(); i++) {
    if (sb.charAt(i) == 'x') { }
}
```

### 2.5 `StringBuilder` 的 `equals` 陷阱

```java
StringBuilder a = new StringBuilder("abc");
StringBuilder b = new StringBuilder("abc");

System.out.println(a.equals(b));       // false！
System.out.println(a.toString().equals(b.toString()));   // true
```

**原因**：`StringBuilder` **没有重写 `equals`**，继承 `Object` 的引用比较。

**为什么没重写**：

- `StringBuilder` 是**可变**的，如果重写 `equals`，把它放进 `HashSet` 后改内容，就会「找不到」（第 5 章坑 3）
- JDK 设计者选择**不重写**，避免误用

**正确的比较方式**：

```java
// ✅ 方式 1：转 String 比较
a.toString().equals(b.toString());

// ✅ 方式 2：CharSequence 工具方法（JDK 11+）
CharSequence.compare(a, b) == 0;

// ✅ 方式 3：contentEquals
a.toString().contentEquals(b);
```

**`CharSequence.compare`**：

```java
CharSequence.compare(a, b);    // 返回 int，类似 compareTo
```

**注意**：`StringBuilder` 实现了 `Comparable<StringBuilder>`，所以可以直接 `a.compareTo(b)`：

```java
a.compareTo(b);    // 0（内容相同）
```

**但 `compareTo` 返回 0 不等于 `equals` 返回 `true`**——这是 `Comparable` 与 `equals` 不一致的经典案例（违反 `Comparable` 契约的建议，但不是强制的）。

### 2.6 文本块（JDK 15+）

#### 2.6.1 基本语法

```java
String s = """
        Hello
        World
        """;
```

**三条语法规则**：

1. **开头 `"""` 后必须换行**（不能在同一行写内容）
2. **结尾 `"""` 的位置决定「附随缩进」**
3. **内容原样保留**（包括换行）

**编译期结果**：

```java
"Hello\nWorld\n"      // 注意最后的 \n
```

#### 2.6.2 附随缩进（Incidental Whitespace）

**规则**：**所有行共同的最小缩进被去掉**。

```java
String s = """
        Hello
        World
        """;
// 结果："Hello\nWorld\n"
// "        "（8 个空格）被去掉了
```

**原理**：

```
① 计算所有非空行 + 结尾 """ 行的最小缩进
   "        Hello"  → 8
   "        World"  → 8
   "        \"\"\""  → 8
   最小 = 8

② 每行去掉 8 个空格
```

**不同缩进的例子**：

```java
String s = """
        Hello
          World
        """;
// 最小缩进 8（结尾 """ 是 8）
// 结果："Hello\n  World\n"（World 保留了 2 个额外空格）
```

**如果结尾 `"""` 缩进更少**：

```java
String s = """
        Hello
        World
""";
// 最小缩进 0（结尾 """ 是 0）
// 结果："        Hello\n        World\n"（缩进全部保留！）
```

**这是最容易踩的坑**：**结尾 `"""` 的缩进决定了基准**。

**推荐写法**：**结尾 `"""` 与内容左对齐**。

```java
// ✅ 推荐：结尾 """ 与内容对齐
String s = """
        Hello
        World
        """;

// ❌ 不推荐：结尾 """ 顶格，内容缩进全保留
String s = """
        Hello
        World
""";
```

#### 2.6.3 转义

**文本块里 `"` 不需要转义**：

```java
String json = """
        {"name": "张三"}
        """;
// 结果：{"name": "张三"}\n
```

**但 `\` 仍需要转义**：

```java
String path = """
        C:\\Users\\bala
        """;
```

**`\` 在行尾表示「不换行」**（行连接）：

```java
String s = """
        Hello \
        World\
        """;
// 结果："Hello World"
// 注意：\ 去掉了换行，且下一行的缩进也被去掉
```

**`\s` 表示空格**（防止被 strip）：

```java
String s = """
        trailing   
        """;
// IDE 可能自动去掉行尾空格 → 内容变了

String s = """
        trailing\s\s\s
        """;
// ✅ 显式 3 个空格，不会被 IDE 去掉
```

#### 2.6.4 文本块的实际结果

```java
String sql = """
        SELECT *
        FROM users
        WHERE id = 1
        """;
```

**实际值**：

```
"SELECT *\nFROM users\nWHERE id = 1\n"
```

**验证**：

```java
System.out.println(sql.length());          // 37
System.out.println(sql.endsWith("\n"));    // true
```

**如果不想末尾换行**：

```java
String sql = """
        SELECT *
        FROM users
        WHERE id = 1""";        // 结尾 """ 紧跟内容
// 结果："SELECT *\nFROM users\nWHERE id = 1"
```

**注意**：这种写法下，`"""` 不能单独占一行，且**附随缩进按最后一行算**。

#### 2.6.5 文本块的运行时行为

**文本块是编译期特性**，运行时就是一个普通 `String`。

```java
String a = """
        Hello
        """;
String b = "Hello\n";

System.out.println(a.equals(b));    // true
System.out.println(a == b);         // true（都在常量池！）
```

**验证**：文本块编译后就是 `ldc` 一个常量。

**所以文本块没有任何运行时开销**——纯语法糖。

#### 2.6.6 文本块与格式化

```java
// 配合 formatted（JDK 15+）
String json = """
        {
          "name": "%s",
          "age": %d
        }
        """.formatted(name, age);

// 配合 String.format
String sql = String.format("""
        SELECT * FROM %s WHERE id = %d
        """, table, id);
```

**`formatted` 是 `String.format` 的实例方法版本**（JDK 15+）：

```java
"name=%s".formatted("张三");       // 等价于 String.format("name=%s", "张三")
```

#### 2.6.7 什么时候不该用文本块

```java
// ❌ 单行字符串
String s = """
        hello""";          // 过度设计

// ✅ 单行用普通字符串
String s = "hello";
```

```java
// ❌ 需要精确控制每行缩进（如 ASCII art）
String art = """
          *
         ***
        *****
        """;
// 附随缩进会破坏图形 → 用 \s 或拼接
```

**规则**：**文本块用于「多行 + 内容有自然缩进」的场景**（SQL、JSON、HTML、YAML）。

---

## 3. 正确用法

### 3.1 `StringBuilder` 的使用决策

```
需要拼接字符串吗？
├─ 否 → String
└─ 是 → 拼接次数？
    ├─ 编译期常量 → 直接用 +（编译器折叠）
    ├─ < 10 次，一次性 → 用 +（JDK 9+ 已优化）
    ├─ 循环 / 大量 → StringBuilder
    └─ 集合 → String.join / Collectors.joining
```

**代码示例**：

```java
// ① 编译期常量
String s1 = "a" + "b" + "c";                    // 折叠成 "abc"

// ② 少量拼接
String s2 = "用户 " + name + " 年龄 " + age;     // 一次 invokedynamic

// ③ 循环拼接
StringBuilder sb = new StringBuilder(estimatedSize);
for (Item item : items) {
    sb.append(item.getName()).append(',');
}

// ④ 集合拼接
String s4 = String.join(",", names);
String s5 = names.stream().collect(Collectors.joining(",", "[", "]"));
```

### 3.2 预估容量

```java
// ❌ 不预估：扩容 3~4 次
StringBuilder sb = new StringBuilder();
for (int i = 0; i < 1000; i++) {
    sb.append("item").append(i).append(',');
}
// 16 → 34 → 70 → 142 → 286 → 574 → 1150 → 2302 → 4606
// 扩容 8 次，拷贝约 9000 字符

// ✅ 预估：0 次扩容
StringBuilder sb = new StringBuilder(1000 * 12);    // 每个 item 约 12 字符
```

**预估方法**：

```java
int estimatedSize = items.size() * 20;    // 每个元素约 20 字符
StringBuilder sb = new StringBuilder(estimatedSize);
```

**收益**：省去 8 次 `Arrays.copyOf`，大字符串时能省 20~30% 时间。

### 3.3 缓冲区复用

```java
// ❌ 每次循环创建新对象
for (Batch batch : batches) {
    StringBuilder sb = new StringBuilder();
    for (Item item : batch) sb.append(item).append(',');
    process(sb.toString());
}

// ✅ 复用同一个 StringBuilder
StringBuilder sb = new StringBuilder(1024);
for (Batch batch : batches) {
    sb.setLength(0);            // 清空，保留容量
    for (Item item : batch) sb.append(item).append(',');
    process(sb.toString());
}
```

**注意**：`setLength(0)` 不会清除底层数组的内容（只是把 `count` 设为 0）。**如果拼的是密码等敏感信息，需要手动清零**：

```java
// 敏感数据
sb.setLength(0);
Arrays.fill(...);      // StringBuilder 没有暴露数组，无法清空
// → 敏感数据不要用 StringBuilder，用 char[]
```

### 3.4 `StringJoiner`（JDK 8+）

```java
StringJoiner sj = new StringJoiner(", ", "[", "]");    // 分隔符、前缀、后缀
sj.add("a").add("b").add("c");
System.out.println(sj);       // "[a, b, c]"
```

**与 `StringBuilder` 对比**：

```java
// StringBuilder 手动处理分隔符
StringBuilder sb = new StringBuilder("[");
for (int i = 0; i < list.size(); i++) {
    if (i > 0) sb.append(", ");
    sb.append(list.get(i));
}
sb.append("]");

// StringJoiner 自动处理
StringJoiner sj = new StringJoiner(", ", "[", "]");
list.forEach(sj::add);

// String.join（最简洁）
String.join(", ", list);
```

**`StringJoiner` 的优势**：

1. **自动处理分隔符**（不会出现首尾多余的分隔符）
2. **支持前缀后缀**
3. **支持空值处理**（`setEmptyValue`）

```java
StringJoiner sj = new StringJoiner(",", "[", "]");
sj.setEmptyValue("(empty)");
System.out.println(sj);       // "(empty)"
```

**`Collectors.joining`** 内部就是 `StringJoiner`：

```java
list.stream().collect(Collectors.joining(", ", "[", "]"));
```

### 3.5 文本块的使用场景

#### SQL

```java
String sql = """
        SELECT u.id, u.name, o.amount
        FROM users u
        JOIN orders o ON o.user_id = u.id
        WHERE u.status = 'ACTIVE'
          AND o.created_at > ?
        ORDER BY o.created_at DESC
        """;
```

**注意**：**MyBatis / JPA 里通常不这么写**（用 XML 或注解），但在 `JdbcTemplate` 里很方便。

#### JSON 测试数据

```java
String requestBody = """
        {
          "userId": 1,
          "items": [
            {"sku": "A001", "qty": 2},
            {"sku": "B002", "qty": 1}
          ]
        }
        """;

mockMvc.perform(post("/orders")
        .contentType(MediaType.APPLICATION_JSON)
        .content(requestBody));
```

#### HTML / 邮件模板

```java
String html = """
        <html>
          <body>
            <h1>订单确认</h1>
            <p>订单号：%s</p>
            <p>金额：%s</p>
          </body>
        </html>
        """.formatted(orderNo, amount);
```

#### YAML / 配置片段

```java
String yaml = """
        server:
          port: 8080
        spring:
          datasource:
            url: jdbc:mysql://localhost:3306/db
        """;
```

#### 正则表达式

```java
// ❌ 单行正则，难读
Pattern p = Pattern.compile("^(?=.*[a-z])(?=.*[A-Z])(?=.*\\d)[a-zA-Z\\d]{8,20}$");

// ✅ 文本块 + 注释
String regex = """
        ^
        (?=.*[a-z])      # 至少一个小写
        (?=.*[A-Z])      # 至少一个大写
        (?=.*\\d)        # 至少一个数字
        [a-zA-Z\\d]{8,20}
        $
        """;
// 注意：需要 Pattern.COMMENTS 标志，且要处理换行
```

**正则 + 文本块需要小心**：文本块里的换行会进入正则。需要 `Pattern.COMMENTS` 或用 `\` 行连接。

### 3.6 文本块的格式保留

```java
// 需要保留行尾空格时
String table = """
        | Name  | Age |
        |-------|-----|
        | Alice | 25  |
        """;
// 行尾空格会被 IDE 自动去掉 → 表格对不齐
```

**修**：用 `\s`。

```java
String table = """
        | Name\s\s| Age\s|
        |-------|-----|
        | Alice\s| 25\s\s|
        """;
```

---

## 4. 版本对照

| 特性 | 版本 | 说明 |
|---|---|---|
| `StringBuffer` | 1.0 | 线程安全，方法 `synchronized` |
| `StringBuilder` | **JDK 5** | 非线程安全，性能更好 |
| `StringJoiner` | **JDK 8** | 分隔符拼接 |
| `String.join` | **JDK 8** | 集合拼接 |
| `StringBuilder` 用 `byte[]` | **JDK 9** | Compact Strings |
| **文本块 `"""`** | **JDK 15** | 多行字符串（JEP 378，JDK 13/14 预览） |
| `String.formatted` | **JDK 15** | `String.format` 的实例方法 |
| `String.stripIndent` | **JDK 12** | 去掉共同缩进（文本块的底层实现） |
| `String.translateEscapes` | **JDK 15** | 处理转义序列 |

**JDK 15 之前的文本块替代**：

```java
// ❌ JDK 15 之前：拼接
String sql = "SELECT *\n" +
             "FROM users\n" +
             "WHERE id = ?";

// ⚠️ 用 String.join + 换行
String sql = String.join("\n",
    "SELECT *",
    "FROM users",
    "WHERE id = ?");

// ✅ JDK 15+
String sql = """
        SELECT *
        FROM users
        WHERE id = ?
        """;
```

**`stripIndent()`（JDK 12+）手动实现文本块效果**：

```java
String s = "    Hello\n    World\n".stripIndent();
// "Hello\nWorld\n"
```

**文本块编译后的字节码**：编译器生成 `String` 常量，**与 `stripIndent` 无关**（编译期就处理好了）。

---

## 5. 对比与选型

### 5.1 `String` vs `StringBuilder` vs `StringBuffer` vs `StringJoiner`

| | `String` | `StringBuilder` | `StringBuffer` | `StringJoiner` |
|---|---|---|---|---|
| 可变 | ❌ | ✅ | ✅ | ✅ |
| 线程安全 | ✅ | ❌ | ✅ | ❌ |
| 分隔符处理 | 手动 | 手动 | 手动 | ✅ 自动 |
| 前缀后缀 | 手动 | 手动 | 手动 | ✅ 自动 |
| 性能 | 拼接 O(n²) | O(n) | O(n) + 锁 | O(n) |
| 适用 | 常量、key | **循环拼接** | 多线程（少用） | **带分隔符的列表** |

**选择**：

```java
// 固定字符串 → String
String s = "hello";

// 循环拼接 → StringBuilder
StringBuilder sb = new StringBuilder();

// 列表带分隔符 → StringJoiner / String.join / Collectors.joining
String s = String.join(",", list);

// 多线程共享 → 不要用 StringBuffer，改用局部 StringBuilder + 最后合并
```

### 5.2 `String.join` vs `Collectors.joining` vs `StringJoiner`

| | `String.join` | `Collectors.joining` | `StringJoiner` |
|---|---|---|---|
| 输入 | `Iterable` / 可变参数 | `Stream` | 逐个 `add` |
| 前缀后缀 | ❌ | ✅ | ✅ |
| 空值处理 | 元素为 `null` 输出 `"null"` | 同 | ✅ `setEmptyValue` |
| 版本 | JDK 8 | JDK 8 | JDK 8 |
| 适用 | 简单拼接 | Stream 管道 | 需要精细控制 |

```java
// String.join
String.join(",", List.of("a", "b"));         // "a,b"

// Collectors.joining
stream.collect(Collectors.joining(",", "[", "]"));    // "[a,b]"

// StringJoiner
StringJoiner sj = new StringJoiner(",", "[", "]");
sj.setEmptyValue("[]");
list.forEach(sj::add);
```

### 5.3 文本块 vs 字符串拼接

| | 文本块 | 字符串拼接 |
|---|---|---|
| 可读性 | ✅ 高（源码即所见） | ❌ 低（大量 `\n` 和 `+`） |
| 转义 | ✅ `"` 不用转义 | ❌ 需要 `\"` |
| 缩进 | ✅ 自动处理 | ❌ 手动 |
| 运行时开销 | 0（编译期常量） | 0（编译期折叠）或少量 |
| 版本要求 | JDK 15+ | 无 |
| 适合 | 多行模板 | 单行 / 动态拼接 |

---

## 6. 常见坑

### 坑 1：`StringBuilder` 用 `equals` 比较

```java
StringBuilder a = new StringBuilder("abc");
StringBuilder b = new StringBuilder("abc");

a.equals(b);                    // ❌ false
a.toString().equals(b.toString());   // ✅ true
```

### 坑 2：`StringBuilder` 作为 `HashMap` 的 key

```java
Map<StringBuilder, String> map = new HashMap<>();
StringBuilder key = new StringBuilder("abc");
map.put(key, "value");

key.append("d");                // 改了 key
map.get(key);                   // null（哈希变了）
```

**规则**：**可变对象不能做哈希 key**（第 5 章坑 3）。

### 坑 3：循环里反复 `toString()`

```java
// ❌ O(n²)
for (int i = 0; i < sb.length(); i++) {
    if (sb.toString().charAt(i) == 'x') { }
}

// ✅ O(n)
for (int i = 0; i < sb.length(); i++) {
    if (sb.charAt(i) == 'x') { }
}
```

### 坑 4：`new StringBuilder()` 不预估容量

```java
// ❌ 多次扩容
StringBuilder sb = new StringBuilder();
for (int i = 0; i < 100000; i++) sb.append(i);

// ✅ 一次分配
StringBuilder sb = new StringBuilder(600000);    // 预估
```

### 坑 5：`StringBuilder.insert(0, ...)` 在循环里

```java
// ❌ O(n²)：每次插入都移动全部元素
StringBuilder sb = new StringBuilder();
for (String s : items) {
    sb.insert(0, s);            // 每次都 arraycopy
}

// ✅ 先 append 再 reverse
StringBuilder sb = new StringBuilder();
for (String s : items) sb.append(s);
sb.reverse();                   // 注意：reverse 是字符级反转，不是元素级！

// ✅ 更好：用 Deque
Deque<String> deque = new ArrayDeque<>();
for (String s : items) deque.addFirst(s);
String result = String.join("", deque);
```

**注意**：`reverse()` 反转的是**字符**，不是**元素**。

```java
StringBuilder sb = new StringBuilder();
sb.append("ab").append("cd");    // "abcd"
sb.reverse();                    // "dcba"（不是 "cdab"）
```

### 坑 6：`deleteCharAt` 在循环里

```java
// ❌ O(n²)：每次删除都移动后面所有字符
for (int i = 0; i < sb.length(); i++) {
    if (sb.charAt(i) == 'x') {
        sb.deleteCharAt(i);     // 索引会错乱，且 O(n)
    }
}

// ✅ 倒序遍历
for (int i = sb.length() - 1; i >= 0; i--) {
    if (sb.charAt(i) == 'x') sb.deleteCharAt(i);
}

// ✅ 或一次 delete 范围
// ✅ 或先标记再批量删除
```

### 坑 7：文本块开头 `"""` 后没换行

```java
String s = """Hello""";      // ❌ 编译错误：文本块必须以换行开始
```

**正确**：

```java
String s = """
        Hello
        """;
```

**例外**：单行文本块可以这样写（JDK 15+ 允许）：

```java
String s = """
        Hello""";           // ✅ 开头换行，结尾紧跟内容
```

### 坑 8：文本块结尾 `"""` 缩进错误

```java
String s = """
        Hello
        World
""";
// 结果："        Hello\n        World\n"（缩进全保留！）
// 因为结尾 """ 在列 0，最小缩进 = 0
```

**修**：**结尾 `"""` 与内容左对齐**。

```java
String s = """
        Hello
        World
        """;
// 结果："Hello\nWorld\n"
```

### 坑 9：文本块里最后一个换行

```java
String s = """
        Hello
        """;
// s = "Hello\n"（末尾有换行）

// 如果不需要末尾换行
String s2 = """
        Hello""";
// s2 = "Hello"
```

### 坑 10：文本块里的 `\` 行连接

```java
String s = """
        Hello \
        World""";
// "Hello World"（注意：中间是一个空格，因为 \ 前有一个空格）
```

**`\` 的行为**：**去掉换行和下一行的前导空白**，但**保留 `\` 前的字符**。

```java
String s = """
        a\
        b""";
// "ab"（没有空格）

String s = """
        a \
        b""";
// "a b"（a 后面有空格）
```

### 坑 11：文本块被 IDE 自动格式化破坏

```java
String json = """
        {
          "a": 1
        }
        """;
```

**IDE 的「格式化代码」可能会重排缩进** → 附随缩进变了 → 内容变了。

**防护**：

- 用 `\s` 显式空格
- 或用 `.stripIndent()` 显式处理
- 或加 `// @formatter:off`

### 坑 12：文本块用于需要精确空白的场景

```java
// ❌ ASCII art 会被附随缩进破坏
String art = """
          *
         ***
        *****
        """;
```

**修**：用 `\s` 或普通字符串拼接。

### 坑 13：`StringBuilder` 传给需要 `String` 的 API

```java
sb.toString();      // 每次调用都创建新 String
```

**注意**：`StringBuilder` 实现了 `CharSequence`，很多 API 接受 `CharSequence`：

```java
// ✅ 不创建新 String
StringBuilder sb = new StringBuilder("abc");
String s = "abcdef".replace(sb, "x");      // 接受 CharSequence

// ❌ 需要 String
someMethod(sb.toString());
```

### 坑 14：`StringBuilder` 的 `chars()` 返回 `IntStream`

```java
sb.chars().forEach(c -> System.out.println((char) c));
```

**注意**：`chars()` 返回的是 **UTF-16 code unit**，不是 code point。emoji 会被拆成两个。

**修**：`codePoints()`。

---

## 7. 自测

### 概念问

**Q1：`StringBuilder` 的扩容策略是怎样的？为什么是 `2 * old + 2`？**

<details>
<summary>参考答案</summary>

**扩容公式**：

```java
newCapacity = (oldCapacity << 1) + 2;    // 即 oldCapacity * 2 + 2
```

**扩容序列**（默认 16）：

```
16 → 34 → 70 → 142 → 286 → 574 → 1150 → ...
```

**为什么 `* 2`**：

**均摊 O(1) 的保证**。等比扩容（2 倍）保证：

- n 次 `append` 的总拷贝量 ≈ `n + n/2 + n/4 + ... = 2n`
- 均摊到每次 `append` 是 O(1)

**对比**：如果每次只扩 1 个字符，总拷贝量 = `1 + 2 + ... + n = n²/2`，退化成 O(n²)。

**为什么 `+ 2`**：

**处理小容量和零容量**：

```java
// 如果只是 *2
new StringBuilder(0);      // capacity = 0
sb.append("a");            // 0 * 2 = 0 → 无限循环！

// 加 2 后
0 * 2 + 2 = 2              // ✅ 能扩容
1 * 2 + 2 = 4
2 * 2 + 2 = 6
```

**另一个原因**：小容量时增长更快，减少扩容次数。

**完整实现**：

```java
private int newCapacity(int minCapacity) {
    int oldCapacity = value.length >> coder;
    int newCapacity = (oldCapacity << 1) + 2;

    // ① 如果算出来的还不够，直接用 minCapacity
    if (newCapacity - minCapacity < 0) {
        newCapacity = minCapacity;
    }

    // ② 溢出保护
    if (newCapacity - MAX_ARRAY_SIZE > 0) {
        newCapacity = hugeCapacity(minCapacity);
    }
    return newCapacity;
}

private static int hugeCapacity(int minCapacity) {
    if (minCapacity < 0) throw new OutOfMemoryError();    // int 溢出
    return (minCapacity > MAX_ARRAY_SIZE) ? Integer.MAX_VALUE : MAX_ARRAY_SIZE;
}
```

**`MAX_ARRAY_SIZE = Integer.MAX_VALUE - 8`**（预留对象头空间）。

**实践建议**：

```java
// 能预估就预估，避免扩容
StringBuilder sb = new StringBuilder(items.size() * 20);
```

</details>

**Q2：文本块的「附随缩进」规则是什么？**

<details>
<summary>参考答案</summary>

**规则：所有非空行 + 结尾 `"""` 行的最小缩进被去掉**。

**计算步骤**：

```
① 找出所有「非空白行」和「结尾 """ 行」的缩进量
② 取最小值 min
③ 每行去掉 min 个前导空白
④ 去掉结尾 """ 行（它不属于内容）
```

**示例 1：正常对齐**

```java
String s = """
        Hello
        World
        """;
```

```
行 1: "        Hello"    缩进 8
行 2: "        World"    缩进 8
行 3: "        \"\"\""      缩进 8  ← 结尾行也参与计算

min = 8
结果："Hello\nWorld\n"
```

**示例 2：内容有额外缩进**

```java
String s = """
        Hello
          World
        """;
```

```
行 1: 缩进 8
行 2: 缩进 10
行 3: 缩进 8

min = 8
结果："Hello\n  World\n"     ← World 保留 2 个额外空格
```

**示例 3：结尾 `"""` 顶格（陷阱）**

```java
String s = """
        Hello
        World
""";
```

```
行 1: 缩进 8
行 2: 缩进 8
行 3: 缩进 0  ← 结尾行参与计算！

min = 0
结果："        Hello\n        World\n"    ← 缩进全保留！
```

**这是最容易踩的坑**。

**示例 4：空行不参与计算**

```java
String s = """
        Hello

        World
        """;
```

```
行 1: 缩进 8
行 2: ""（空行，不参与）
行 3: 缩进 8
行 4: 缩进 8（结尾）

min = 8
结果："Hello\n\nWorld\n"
```

**行尾空白会被去掉**（除非用 `\s`）。

**为什么这样设计**：

让文本块**在源码里能自然缩进**（跟随代码块），但**运行时内容是「逻辑上的」**（不带代码缩进）。

**对比其他语言**：

| 语言 | 规则 |
|---|---|
| Java 文本块 | 去掉最小公共缩进 |
| Python `"""` | 完全保留（需手动 `textwrap.dedent`） |
| Kotlin `"""` | 去掉最小公共缩进 + `trimIndent()` |
| JavaScript 模板字符串 | 完全保留 |

**实用建议**：

```java
// ✅ 结尾 """ 与内容左对齐
String s = """
        content
        """;

// ❌ 不要顶格
String s = """
        content
""";
```

</details>

**Q3：`StringBuilder` 为什么没有重写 `equals`？**

<details>
<summary>参考答案</summary>

**因为 `StringBuilder` 是可变对象，重写 `equals` 会违反「可变对象不能做哈希 key」的原则**。

**如果重写了 `equals`**：

```java
// 假设 StringBuilder 重写了 equals（实际没有）
StringBuilder a = new StringBuilder("abc");
StringBuilder b = new StringBuilder("abc");

a.equals(b);       // 假设 true

Set<StringBuilder> set = new HashSet<>();
set.add(a);

a.append("d");     // 改了内容
set.contains(a);   // 假设 false（哈希变了）
// 💥 对象在集合里但找不到 → 内存泄漏
```

**JDK 设计者的选择**：

1. **不重写 `equals`** → 继承 `Object` 的引用比较 → 语义明确（「是不是同一个对象」）
2. **实现 `Comparable`** → 提供 `compareTo` 做内容比较

```java
public final class StringBuilder
    extends AbstractStringBuilder
    implements java.io.Serializable, Comparable<StringBuilder>, CharSequence {

    @Override
    public int compareTo(StringBuilder another) {
        return super.compareTo(another);      // 内容比较
    }
}
```

**这导致的不一致**：

```java
StringBuilder a = new StringBuilder("abc");
StringBuilder b = new StringBuilder("abc");

a.compareTo(b) == 0;      // true（内容相同）
a.equals(b);              // false（不同对象）
```

**违反 `Comparable` 契约的建议**（Javadoc 说「强烈建议 `compareTo` 与 `equals` 一致」，但不是强制的）。

**正确的比较方式**：

```java
// 方式 1：转 String
a.toString().equals(b.toString());

// 方式 2：CharSequence.compare（JDK 11+）
CharSequence.compare(a, b) == 0;

// 方式 3：contentEquals
a.toString().contentEquals(b);
```

**对比 `String`**：

```java
// String 不可变，重写 equals 安全
"abc".equals("abc");      // true
```

**这也解释了为什么 `StringBuilder` 不能做 `Map` 的 key**——即使没有 `equals`，改了内容也会导致哈希变化（如果用了 `Objects.hash`）。

**JDK 中类似的「不重写 equals」的可变类**：

- `StringBuilder` / `StringBuffer`
- `AtomicInteger` / `AtomicLong`
- `java.util.Date`（**重写了**，但这是个历史错误——`Date` 可变却有 `equals`）
- `java.sql.Timestamp`

**`Date` 的教训**：

```java
Set<Date> set = new HashSet<>();
Date d = new Date();
set.add(d);
d.setTime(0);            // 改时间
set.contains(d);         // false（哈希变了）
```

**`java.util.Date` 是可变的却重写了 `equals`/`hashCode`，这是 JDK 里公认的设计失误**。所以 JDK 8 引入了不可变的 `java.time.*`。

</details>

### 对比问

**Q4：`StringBuilder` 和 `StringBuffer` 有什么区别？为什么现在几乎不用 `StringBuffer`？**

<details>
<summary>参考答案</summary>

| | `StringBuilder` | `StringBuffer` |
|---|---|---|
| 线程安全 | ❌ | ✅（所有方法 `synchronized`） |
| 性能 | 快 | 慢（锁开销） |
| 出现版本 | JDK 5 | JDK 1.0 |
| 内部实现 | 继承 `AbstractStringBuilder` | 同 |
| `toString` 缓存 | ❌ | ✅（`toStringCache`） |

**`StringBuffer` 的 `toStringCache`**：

```java
public synchronized String toString() {
    if (toStringCache == null) {
        toStringCache = StringLatin1.newString(value, 0, count);
    }
    return toStringCache;      // 缓存，多次调用只创建一次
}
```

**注意**：任何修改操作都会清空缓存：

```java
public synchronized StringBuffer append(String str) {
    toStringCache = null;      // 清空
    super.append(str);
    return this;
}
```

**为什么几乎不用**：

**① 真正的多线程拼接场景很少**

```java
// 多线程拼接通常是「各自拼各自的，最后合并」
List<Callable<String>> tasks = ...;      // 每个 task 内部用局部 StringBuilder
List<String> parts = executor.invokeAll(tasks)...;
String result = String.join("", parts);
```

**② 锁粒度太粗**

```java
public synchronized StringBuffer append(String str) { ... }
// 整个方法加锁，连 count 的读写都被锁住
```

**③ 性能差距明显**

| 方式 | 100 万次 append |
|---|---|
| `StringBuilder` | ~50 ms |
| `StringBuffer` | ~200 ms |
| `String +=` | ~60 s |

**④ `synchronized` 不等于「安全」**

```java
StringBuffer sb = new StringBuffer();

// 线程 A
sb.append("a");

// 线程 B
sb.append("b");

// 虽然每个 append 是原子的，但「先检查再追加」这种复合操作仍不安全
if (sb.length() < 10) {
    sb.append("x");      // 竞态：检查后别的线程可能已经加了
}
```

**⑤ 更好的并发方案**

```java
// 用 StringBuilder + 外部同步（更灵活）
StringBuilder sb = new StringBuilder();
synchronized (sb) {
    if (sb.length() < 10) sb.append("x");
}

// 或用并发容器
Queue<String> queue = new ConcurrentLinkedQueue<>();
queue.add("a");
String result = String.join("", queue);
```

**什么时候还用 `StringBuffer`**：

- 维护遗留代码
- 极少数「确实多个线程共享同一个缓冲区」且「不想自己加锁」的场景

**结论**：**新代码一律用 `StringBuilder`**。

</details>

**Q5：`String.join`、`Collectors.joining`、`StringJoiner` 怎么选？**

<details>
<summary>参考答案</summary>

| | `String.join` | `Collectors.joining` | `StringJoiner` |
|---|---|---|---|
| 输入 | `Iterable` / 可变参数 / `CharSequence...` | `Stream` | 逐个 `add` |
| 分隔符 | ✅ | ✅ | ✅ |
| 前缀后缀 | ❌ | ✅ | ✅ |
| 空集合 | 返回 `""` | 返回 `""`（或前后缀） | `toString()` 返回前后缀 |
| `setEmptyValue` | ❌ | ❌ | ✅ |
| 适用 | 简单拼接 | Stream 管道 | 精细控制 |

**`String.join`（最简洁）**：

```java
String.join(",", List.of("a", "b", "c"));          // "a,b,c"
String.join("-", "a", "b", "c");                   // "a-b-c"
String.join("", list);                             // 无分隔符
```

**限制**：不能加前缀后缀。

**`Collectors.joining`（Stream 场景）**：

```java
list.stream()
    .map(User::getName)
    .collect(Collectors.joining(", ", "[", "]"));   // "[a, b, c]"
```

**限制**：只能用于 `Stream`。

**`StringJoiner`（需要精细控制）**：

```java
StringJoiner sj = new StringJoiner(", ", "[", "]");
sj.setEmptyValue("[]");                // 空集合时的输出
list.forEach(sj::add);
String result = sj.toString();
```

**`StringJoiner.merge`（合并多个）**：

```java
StringJoiner a = new StringJoiner(",").add("a").add("b");
StringJoiner b = new StringJoiner(",").add("c");
a.merge(b);
System.out.println(a);      // "a,b,c"
```

**选择流程**：

```
在 Stream 里吗？
├─ 是 → Collectors.joining（需要前后缀）或 String.join（不需要）
└─ 否 → 有集合吗？
    ├─ 有 → 需要前后缀吗？
    │    ├─ 是 → StringJoiner
    │    └─ 否 → String.join
    └─ 无（逐个处理）→ StringJoiner
```

**性能**：三者都基于 `StringBuilder`（`StringJoiner` 内部就是 `StringBuilder`），差异可忽略。

**`String.join` 的内部实现**：

```java
public static String join(CharSequence delimiter, Iterable<? extends CharSequence> elements) {
    Objects.requireNonNull(delimiter);
    Objects.requireNonNull(elements);
    StringJoiner joiner = new StringJoiner(delimiter);
    for (CharSequence cs : elements) {
        joiner.add(cs);
    }
    return joiner.toString();
}
```

**所以 `String.join` 就是 `StringJoiner` 的简化版**。

**元素为 `null` 的行为**：

```java
String.join(",", Arrays.asList("a", null, "b"));    // "a,null,b"
// null 被转成字符串 "null"（StringJoiner.add 内部调 String.valueOf）
```

**如果需要跳过 `null`**：

```java
list.stream()
    .filter(Objects::nonNull)
    .collect(Collectors.joining(","));
```

</details>

### 场景问

**Q6：你的代码里有个方法要拼接 10 万条记录的 CSV，跑一次要 30 秒。用 `StringBuilder` 优化后变成 200 毫秒，但内存占用飙升到 500 MB。为什么？怎么进一步优化？**

<details>
<summary>参考答案</summary>

**原因**：`StringBuilder` 解决了 O(n²) 的时间问题，但**所有内容都在内存里**。

**内存估算**：

```
10 万条记录 × 每条约 100 字符 = 1000 万字符
StringBuilder 内部 byte[] ≈ 10 MB（Latin1）
toString() 再复制一份 ≈ 10 MB
转成 byte[] 写出再复制 ≈ 10 MB
```

**500 MB 从哪来**（可能的原因）：

1. **`toString()` 后又 `getBytes()`**：两份拷贝
2. **中间结果没释放**：`List<String>` 累积了所有行
3. **`StringBuilder` 扩容到 2 倍**：实际占用可能是需要的 2 倍
4. **GC 没及时回收**：老年代堆积

**优化方案**：

**① 流式写出，不累积**

```java
// ❌ 全部拼完再写
StringBuilder sb = new StringBuilder();
for (Record r : records) {
    sb.append(toCsvLine(r)).append('\n');
}
Files.writeString(path, sb.toString());       // 两份内存

// ✅ 边拼边写
try (BufferedWriter writer = Files.newBufferedWriter(path, StandardCharsets.UTF_8)) {
    StringBuilder sb = new StringBuilder(1024);    // 复用
    for (Record r : records) {
        sb.setLength(0);                           // 清空
        toCsvLine(r, sb);
        writer.write(sb.toString());
        writer.newLine();
    }
}
```

**内存占用**：从 O(n) 降到 O(1)（每行约 100 字符）。

**② 如果必须返回 `String`，至少避免多次拷贝**

```java
// ❌ 三次拷贝
StringBuilder sb = new StringBuilder();
// ... 拼接 ...
String s = sb.toString();                    // 拷贝 1
byte[] bytes = s.getBytes(UTF_8);            // 拷贝 2
outputStream.write(bytes);

// ✅ 直接转 byte[]（JDK 没有直接 API，但可以）
// 或直接用 OutputStreamWriter
try (Writer w = new OutputStreamWriter(outputStream, StandardCharsets.UTF_8)) {
    w.write(sb.toString());                  // 内部流式编码
}
```

**③ 用 `BufferedWriter` 批量写**

```java
try (BufferedWriter writer = new BufferedWriter(
        new OutputStreamWriter(out, StandardCharsets.UTF_8), 8192)) {
    for (Record r : records) {
        writer.write(toCsvLine(r));
        writer.write('\n');
    }
}
```

**`BufferedWriter` 的 8 KB 缓冲区**把多次小写合并成大块写，减少系统调用。

**④ 用流式 CSV 库**

```java
// Apache Commons CSV
try (CSVPrinter printer = new CSVPrinter(writer, CSVFormat.DEFAULT)) {
    for (Record r : records) {
        printer.printRecord(r.id(), r.name(), r.amount());
    }
}
```

**收益**：自动处理转义、引号、换行，内存 O(1)。

**⑤ 如果数据来自数据库，用游标 / 流式查询**

```java
// ❌ 一次查 10 万条到内存
List<Record> records = jdbcTemplate.query("SELECT * FROM big_table", rowMapper);

// ✅ 流式查询
jdbcTemplate.query("SELECT * FROM big_table", rs -> {
    try (BufferedWriter w = ...) {
        while (rs.next()) {
            w.write(toCsvLine(rs));
            w.newLine();
        }
    }
});
```

**MyBatis 的 `ResultHandler`** 或 **`Cursor`** 也能流式处理。

**完整优化后的代码**：

```java
public void exportCsv(Path path) throws IOException {
    try (BufferedWriter writer = Files.newBufferedWriter(path, StandardCharsets.UTF_8, 
                                                          StandardOpenOption.CREATE, 
                                                          StandardOpenOption.TRUNCATE_EXISTING);
         Stream<Record> stream = recordRepository.streamAll()) {    // 流式查询

        StringBuilder sb = new StringBuilder(256);

        writer.write("id,name,amount\n");

        Iterator<Record> it = stream.iterator();
        while (it.hasNext()) {
            Record r = it.next();
            sb.setLength(0);
            sb.append(r.id()).append(',')
              .append(escapeCsv(r.name())).append(',')
              .append(r.amount());
            writer.write(sb.toString());
            writer.write('\n');
        }
    }
}
```

**性能对比**：

| 方案 | 时间 | 峰值内存 |
|---|---|---|
| `String +=` | 30 s | 500 MB+ |
| `StringBuilder` 全拼 | 200 ms | 500 MB |
| `StringBuilder` + 流式写 | 250 ms | **< 10 MB** |
| `StringBuilder` + `BufferedWriter` | 200 ms | < 10 MB |

**关键结论**：

> **`StringBuilder` 解决「时间」，`BufferedWriter` 解决「空间」。两者要配合使用。**

**排查内存问题的工具**：

```bash
# 堆转储
jmap -dump:format=b,file=heap.hprof <pid>

# 或用 JFR
java -XX:StartFlightRecording=duration=60s,filename=rec.jfr MyApp

# 用 MAT / VisualVM 分析
```

</details>

**Q7：你用文本块写了一段 SQL，本地跑正常，部署到服务器后 SQL 语法错误。为什么？**

<details>
<summary>参考答案</summary>

**最常见的原因：附随缩进导致 SQL 里多了/少了空格，或者行尾有隐藏字符**。

**场景 1：结尾 `"""` 顶格导致缩进全保留**

```java
// 本地（IDE 自动格式化，结尾 """ 对齐）
String sql = """
        SELECT *
        FROM users
        """;
// 实际值："SELECT *\nFROM users\n" ✅

// 服务器上的代码（有人改成了顶格）
String sql = """
        SELECT *
        FROM users
""";
// 实际值："        SELECT *\n        FROM users\n" ← 前面有 8 个空格！
// 某些数据库能容忍，某些不能
```

**场景 2：行尾空格被 IDE 自动删除**

```java
String sql = """
        SELECT name,   
               age     
        FROM users
        """;
// IDE 保存时删掉行尾空格 → 内容变了
```

**修**：用 `\s` 显式空格。

**场景 3：`\r\n` vs `\n`**

```java
// Windows 上 Git 自动转换 CRLF
// 文本块里的换行在编译后是 \n（Java 规范规定）
// 但如果从文件读取 SQL，可能是 \r\n
```

**文本块的换行**：**编译期统一为 `\n`**（Java 语言规范），不受平台影响。

```java
String s = """
        a
        b
        """;
System.out.println(s.contains("\r"));    // false（永远没有 \r）
```

**但**：如果 SQL 是从文件读的（`Files.readString`），可能是 `\r\n`。

**场景 4：SQL 里有 `?` 占位符被格式化破坏**

```java
String sql = """
        SELECT * FROM users WHERE id = ?
        """.formatted(id);      // ❌ ? 不是 %s，formatted 无效
```

**注意**：`.formatted()` 用的是 `%s` 语法，不是 `?`。

**场景 5：IDE 的代码格式化重排了缩进**

IntelliJ / Eclipse 的「Reformat Code」可能改变文本块内的缩进：

```java
// 格式化前
String sql = """
        SELECT *
        FROM users
        """;

// 格式化后（如果开启了「保留文本块缩进」以外的选项）
String sql = """
    SELECT *
    FROM users
    """;
// 附随缩进从 8 变成 4 → 内容不变（都会被去掉）✅
```

**实际上**：只要**结尾 `"""` 与内容左对齐**，格式化改变整体缩进**不影响内容**（因为附随缩进会全部去掉）。

**真正危险的是**：内容本身有**额外缩进**时（如嵌套 SQL、JSON），格式化可能改变相对缩进。

**场景 6：不同 JDK 版本的文本块行为差异**

文本块在 **JDK 13/14 是预览特性**，**JDK 15 正式**。预览版的行为有过变化：

```java
// JDK 13 预览版
// 结尾 """ 的处理规则与 JDK 15 不同
```

**如果服务器用 JDK 14 而本地用 JDK 17**，可能有细微差异。

**排查方法**：

```java
// 打印实际内容（用可见字符）
String sql = """
        SELECT *
        FROM users
        """;
System.out.println("[" + sql.replace("\n", "\\n").replace(" ", "·") + "]");
// 输出：[SELECT·*\\nFROM·users\\n]
// 如果看到 [········SELECT...] 说明缩进没去掉
```

**预防措施**：

**① 显式 `stripIndent()`**（虽然文本块已经处理，但双重保险）

```java
String sql = """
        SELECT *
        FROM users
        """.stripIndent();
```

**② 用 `formatted` 前先 trim**

```java
String sql = """
        SELECT *
        FROM users
        """.strip();      // 去掉首尾空白
```

**③ 单元测试断言确切内容**

```java
@Test
void sqlShouldBeExact() {
    String sql = buildSql();
    assertThat(sql).isEqualTo("SELECT *\nFROM users\n");
}
```

**④ 加 IDE 格式化豁免**

```java
// @formatter:off
String sql = """
        SELECT *
        FROM users
        """;
// @formatter:on
```

**⑤ 用 `.trim()` 或 `.strip()` 去掉末尾换行**

```java
// JDBC 驱动通常不介意末尾换行，但某些数据库的存储过程定义会介意
String sql = """
        SELECT *
        FROM users
        """.strip();
// "SELECT *\nFROM users"（无末尾换行）
```

**根本建议**：

> **文本块里的内容，用单元测试固定下来**。它是「字符串常量」，就应该像常量一样被测试。

</details>

---

## 8. 延伸阅读

| 想深入 | 看什么 |
|---|---|
| `String` 的不可变性 | 本卷第 6 章 |
| 集合拼接与 Stream | 第 4 卷第 3 章 |
| 字符编码 | 第 6 章 2.6 |
| `StringBuilder` 源码 | JDK `AbstractStringBuilder` |
| JEP 378 文本块 | OpenJDK 文档 |
| JEP 280 invokedynamic 字符串拼接 | OpenJDK 文档 |

---

**下一章** → [第 8 章 · `Record` 与不可变数据](08-Record与不可变数据.md)