# 第 10 章 · `BigDecimal` 与金额计算

> **一句话结论**：`double` 是**二进制浮点**，`0.1` 无法精确表示，所以**任何涉及金额的计算都必须用 `BigDecimal`**。
> `BigDecimal` 由 **`BigInteger` 非标度值 + `int` 标度（scale）** 组成，是**精确的十进制表示**。
> 三个必须记住的规则：**① 用 `new BigDecimal(String)` 或 `valueOf`，不要用 `new BigDecimal(double)`**；
> **② `equals` 比较「值 + scale」，比较大小必须用 `compareTo`**；**③ 除法必须指定 `RoundingMode`，否则可能抛 `ArithmeticException`**。

---

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 为什么 `0.1 + 0.2 != 0.3`？ | 第 1 卷第 2 章「零基础必读：二进制」 |
| 2. `float` / `double` 的精度是多少位？ | 第 1 卷第 2 章 3.2 |
| 3. `equals` 与 `compareTo` 的区别？ | 第 5 章 2.5 |

---

## 1. 它解决什么问题

### 1.1 `double` 的精度灾难

```java
System.out.println(0.1 + 0.2);              // 0.30000000000000004
System.out.println(1.0 - 0.9);              // 0.09999999999999998
System.out.println(0.1 * 3);                // 0.30000000000000004
System.out.println(4.35 * 100);             // 434.99999999999994
```

**金额场景的后果**：

```java
// 商品 0.1 元，买 3 件
double total = 0.1 * 3;
System.out.println(total);                  // 0.30000000000000004

// 累加 100 万笔 0.01 元
double sum = 0;
for (int i = 0; i < 1_000_000; i++) sum += 0.01;
System.out.println(sum);                    // 10000.000000000002
// 对账差 0.000000000002 元 → 财务系统报警
```

**更严重的**：

```java
// 判断是否相等
double a = 0.1 + 0.2;
double b = 0.3;
System.out.println(a == b);                 // false！

// 金额比较
if (order.getAmount() == expected) {        // ❌ 永远可能不等
    // ...
}
```

### 1.2 为什么 `double` 不精确

**`double` 是 IEEE 754 双精度二进制浮点**：

```
值 = (-1)^sign × 1.mantissa × 2^exponent
```

**`0.1` 的二进制表示是无限循环小数**：

```
0.1（十进制）= 0.000110011001100110011001100110011...（二进制）
                ↑ 循环 "0011"
```

**53 位尾数存不下** → 必须截断 → **存储的值 ≈ 0.1000000000000000055511151231257827**。

**`0.2` 同理**，两个「近似值」相加，误差累积。

**关键结论**：

> **`double` 能精确表示的十进制小数，只有「分母是 2 的幂」的那些**（0.5、0.25、0.125…）。
> **0.1、0.2、0.3 全都不行。**

### 1.3 `BigDecimal` 怎么解决

**`BigDecimal` 用「十进制」存储**：

```java
public class BigDecimal extends Number implements Comparable<BigDecimal> {
    private final BigInteger intVal;    // 非标度值（unscaled value）
    private final int scale;            // 标度（小数点后位数）
    // 值 = intVal × 10^(-scale)
}
```

**举例**：

```java
new BigDecimal("123.45");
// intVal = 12345
// scale  = 2
// 值 = 12345 × 10^(-2) = 123.45
```

**因为用「十进制整数 + 十进制标度」，`0.1` 就是 `intVal=1, scale=1`，精确无误**。

```java
new BigDecimal("0.1").add(new BigDecimal("0.2"));    // 0.3 ✅
```

---

## 2. 核心原理

### 2.1 内部结构详解

```java
public class BigDecimal extends Number implements Comparable<BigDecimal> {
    private final BigInteger intVal;    // 非标度值
    private final int scale;            // 标度（可为负）
    private final int precision;        // 有效数字位数（缓存）
    // JDK 8 之前还有 intCompact（long 优化），JDK 9+ 简化
}
```

**`scale` 可以为负**：

```java
new BigDecimal("1E+3");       // intVal=1, scale=-3, 值 = 1 × 10^3 = 1000
new BigDecimal("1000");       // intVal=1000, scale=0, 值 = 1000
// 两者 compareTo == 0，但 equals == false（scale 不同）
```

**`scale` 的意义**：

| `BigDecimal` | `intVal` | `scale` | 值 |
|---|---|---|---|
| `new BigDecimal("123.45")` | 12345 | 2 | 123.45 |
| `new BigDecimal("123.4500")` | 1234500 | 4 | 123.4500 |
| `new BigDecimal("1E+3")` | 1 | -3 | 1000 |
| `new BigDecimal("0.001")` | 1 | 3 | 0.001 |

**精度 vs 标度**：

```java
BigDecimal bd = new BigDecimal("123.4500");
bd.precision();      // 7（有效数字位数：1,2,3,4,5,0,0）
bd.scale();          // 4（小数位数）
bd.unscaledValue();  // 1234500
```

**`precision` = 非标度值的十进制位数**。

```java
new BigDecimal("0.001").precision();    // 1（非标度值 1 只有 1 位）
new BigDecimal("0.001").scale();        // 3
```

### 2.2 四种创建方式（关键！）

```java
// ① 字符串（推荐）
new BigDecimal("0.1");                  // 精确 0.1

// ② valueOf（推荐，内部用 Double.toString）
BigDecimal.valueOf(0.1);                // 精确 0.1

// ③ double 构造（❌ 危险！）
new BigDecimal(0.1);                    // 0.1000000000000000055511151231257827...

// ④ int / long 构造（安全）
new BigDecimal(100);                    // 100
new BigDecimal(100L);                   // 100
```

**`new BigDecimal(0.1)` 的灾难**：

```java
System.out.println(new BigDecimal(0.1));
// 0.1000000000000000055511151231257827021181583404541015625
```

**因为 `0.1` 这个 `double` 字面量本身就不是精确的 0.1**，构造方法只是「如实转换」。

**`BigDecimal.valueOf(double)` 为什么安全**：

```java
public static BigDecimal valueOf(double val) {
    return new BigDecimal(Double.toString(val));    // ← 先转字符串！
}
```

**`Double.toString(0.1)` 返回 `"0.1"`**（Java 规范要求「最短能唯一还原的字符串」），所以 `valueOf` 得到精确的 0.1。

**⚠️ 但 `valueOf` 也有极限**：

```java
BigDecimal.valueOf(0.1 + 0.2);      // 0.30000000000000004
// 因为 0.1+0.2 在 double 阶段就已经错了
```

**规则**：**只要值来自 `double` 计算，就无法挽救。必须从源头避免 `double`**。

**`BigDecimal` 与 `double` 的转换**：

```java
// BigDecimal → double（可能丢精度）
bd.doubleValue();
bd.floatValue();

// double → BigDecimal（❌ 不要用构造方法）
new BigDecimal(0.1);                // 错
BigDecimal.valueOf(0.1);            // ✅ 但仍有 double 的原始误差

// 最安全：从字符串来
new BigDecimal("0.1");
```

**从 JSON 反序列化**：

```java
// Jackson 默认用 BigDecimal(String) 还是 BigDecimal(double)？
// → 用 BigDecimal(String)，安全 ✅
// 但要注意：如果 JSON 里是数字字面量 0.1，Jackson 会解析成 BigDecimal("0.1")
```

**Jackson 的配置**：

```java
ObjectMapper mapper = new ObjectMapper()
    .enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS);   // 所有浮点用 BigDecimal
```

**这很重要**：如果 DTO 字段是 `double`，JSON 里的 `0.1` 会先变 `double` 再变 `BigDecimal` → 精度已丢。

### 2.3 四则运算

```java
BigDecimal a = new BigDecimal("10.5");
BigDecimal b = new BigDecimal("3");

a.add(b);           // 13.5
a.subtract(b);      // 7.5
a.multiply(b);      // 31.5
a.divide(b);        // 3.5
```

**`divide` 的陷阱**：

```java
BigDecimal one = BigDecimal.ONE;
BigDecimal three = new BigDecimal("3");

one.divide(three);
// 💥 ArithmeticException: Non-terminating decimal expansion; no exact representable decimal result.
```

**因为 1/3 = 0.3333... 无限循环，`BigDecimal` 无法精确表示**。

**必须指定精度和舍入模式**：

```java
one.divide(three, 2, RoundingMode.HALF_UP);         // 0.33
one.divide(three, 10, RoundingMode.HALF_UP);        // 0.3333333333

// 或指定 scale（用默认舍入模式，JDK 9+ 不推荐）
one.divide(three, 2, RoundingMode.HALF_EVEN);       // 0.33
```

**`divide` 的三种重载**：

```java
// ① 精确除法（不能整除则抛异常）
a.divide(b);

// ② 指定 scale + 舍入模式（推荐）
a.divide(b, 2, RoundingMode.HALF_UP);

// ③ 指定 MathContext（精度 + 舍入模式）
a.divide(b, new MathContext(10, RoundingMode.HALF_UP));
```

**规则**：**生产代码里 `divide` 永远要指定舍入模式**。

### 2.4 八种舍入模式

| 模式 | 含义 | 2.5 → | -2.5 → | 1.25（保留 1 位） |
|---|---|---|---|---|
| `UP` | 远离零 | 3 | -3 | 1.3 |
| `DOWN` | 向零 | 2 | -2 | 1.2 |
| `CEILING` | 向正无穷 | 3 | -2 | 1.3 |
| `FLOOR` | 向负无穷 | 2 | -3 | 1.2 |
| `HALF_UP` | 四舍五入（远离零） | 3 | -3 | 1.3 |
| `HALF_DOWN` | 五舍六入（向零） | 2 | -2 | 1.2 |
| `HALF_EVEN` | 银行家舍入 | 2 | -2 | 1.2 |
| `UNNECESSARY` | 断言无需舍入 | 抛异常 | 抛异常 | 抛异常 |

**`HALF_EVEN`（银行家舍入）详解**：

**规则**：**四舍六入，五取偶**。

```java
// 保留 0 位小数
new BigDecimal("2.5").setScale(0, RoundingMode.HALF_EVEN);    // 2（2 是偶数）
new BigDecimal("3.5").setScale(0, RoundingMode.HALF_EVEN);    // 4（4 是偶数）
new BigDecimal("2.51").setScale(0, RoundingMode.HALF_EVEN);   // 3（大于 5）
new BigDecimal("2.49").setScale(0, RoundingMode.HALF_EVEN);   // 2（小于 5）
```

**为什么要银行家舍入**：

**避免统计偏差**。假设大量金额都是 `x.5`，用 `HALF_UP` 会**系统性偏高**：

```
1.5 → 2 (+0.5)
2.5 → 3 (+0.5)
3.5 → 4 (+0.5)
4.5 → 5 (+0.5)
平均误差 = +0.5

用 HALF_EVEN：
1.5 → 2 (+0.5)
2.5 → 2 (-0.5)
3.5 → 4 (+0.5)
4.5 → 4 (-0.5)
平均误差 = 0
```

**这是 IEEE 754 的默认舍入模式，也是财务系统的推荐做法**。

**但中国的财务习惯是 `HALF_UP`**（四舍五入）。

**选择建议**：

| 场景 | 模式 |
|---|---|
| 中国财务（发票、账单） | `HALF_UP` |
| 国际金融（IEEE 754） | `HALF_EVEN` |
| 税费计算（不能多收） | `DOWN` 或 `FLOOR` |
| 折扣（不能少收） | `UP` 或 `CEILING` |
| 断言「必须整除」 | `UNNECESSARY` |

**`UNNECESSARY` 的用法**：

```java
// 断言「这个除法能整除」
a.divide(b, RoundingMode.UNNECESSARY);
// 如果不能整除 → 抛 ArithmeticException
// 用于「分账必须精确分配」的场景
```

### 2.5 `setScale` 与 `stripTrailingZeros`

```java
BigDecimal bd = new BigDecimal("123.4500");

// setScale：设置小数位数
bd.setScale(2);                              // 💥 ArithmeticException（会丢精度）
bd.setScale(2, RoundingMode.HALF_UP);        // 123.45
bd.setScale(6, RoundingMode.HALF_UP);        // 123.450000
bd.setScale(0, RoundingMode.HALF_UP);        // 123

// stripTrailingZeros：去掉末尾的 0
bd.stripTrailingZeros();                     // 123.45（scale 从 4 变 2）

// 但有个坑
new BigDecimal("100").stripTrailingZeros();  // 1E+2（scale = -2！）
```

**`stripTrailingZeros` 的坑**：

```java
new BigDecimal("100").stripTrailingZeros().toString();      // "1E+2"
new BigDecimal("100").stripTrailingZeros().toPlainString(); // "100"
```

**修**：

```java
// 方式 1：用 toPlainString
bd.stripTrailingZeros().toPlainString();

// 方式 2：确保 scale >= 0
BigDecimal stripped = bd.stripTrailingZeros();
if (stripped.scale() < 0) {
    stripped = stripped.setScale(0);
}
```

**JDK 8+ 的 `stripTrailingZeros` 行为有变化**（JDK-6480539 修复后，`0.00` → `0`）。

**`toString` vs `toPlainString` vs `toEngineeringString`**：

```java
BigDecimal bd = new BigDecimal("1E+3");

bd.toString();              // "1E+3"（可能用科学计数法）
bd.toPlainString();         // "1000"（永不用科学计数法）✅
bd.toEngineeringString();   // "1E+3"（工程计数法，指数是 3 的倍数）
```

**规则**：**展示给用户用 `toPlainString()`**。

### 2.6 `equals` vs `compareTo`

**这是 `BigDecimal` 最容易踩的坑**。

```java
BigDecimal a = new BigDecimal("1.0");
BigDecimal b = new BigDecimal("1.00");

a.equals(b);            // ❌ false（scale 不同：1 vs 2）
a.compareTo(b);         // ✅ 0（值相同）
```

**`equals` 的实现**：

```java
public boolean equals(Object x) {
    if (!(x instanceof BigDecimal xDec)) return false;
    if (x == this) return true;
    if (this.scale != xDec.scale) return false;         // ← scale 必须相同！
    return this.intVal.equals(xDec.intVal);
}
```

**`compareTo` 的实现**：

```java
public int compareTo(BigDecimal val) {
    // 先比符号，再比数值（忽略 scale）
    // 1.0 与 1.00 返回 0
}
```

**后果**：

```java
// ❌ 用 equals 比较金额
if (amount.equals(BigDecimal.ZERO)) { }       // 1.00 不等于 0？

// ❌ 用 BigDecimal 做 HashSet / HashMap key
Set<BigDecimal> set = new HashSet<>();
set.add(new BigDecimal("1.0"));
set.contains(new BigDecimal("1.00"));         // false！
```

**正确做法**：

```java
// ✅ 比较大小用 compareTo
if (amount.compareTo(BigDecimal.ZERO) == 0) { }
if (amount.compareTo(other) < 0) { }          // amount < other
if (amount.compareTo(other) > 0) { }          // amount > other

// ✅ 做 key 前统一 scale
Set<BigDecimal> set = new HashSet<>();
set.add(new BigDecimal("1.0").setScale(2, RoundingMode.HALF_UP));
set.contains(new BigDecimal("1.00").setScale(2, RoundingMode.HALF_UP));    // true
```

**`TreeSet` / `TreeMap` 用 `compareTo`，所以没这个问题**：

```java
Set<BigDecimal> treeSet = new TreeSet<>();
treeSet.add(new BigDecimal("1.0"));
treeSet.contains(new BigDecimal("1.00"));     // ✅ true（用 compareTo）
```

**但 `TreeSet` 会「吞掉」不同 scale 的值**：

```java
TreeSet<BigDecimal> set = new TreeSet<>();
set.add(new BigDecimal("1.0"));
set.add(new BigDecimal("1.00"));        // 被忽略（compareTo == 0）
set.size();                             // 1
```

**规则**：

> **`BigDecimal` 的 `equals` 是「类型级精确比较」，`compareTo` 是「数值比较」。**
> **比较金额永远用 `compareTo`。**

**这也是「`BigDecimal` 违反 `Comparable` 与 `equals` 一致性」的经典案例**（Javadoc 里明确说明了）。

### 2.7 `BigDecimal` 的不可变性

```java
BigDecimal a = new BigDecimal("10");
a.add(new BigDecimal("5"));         // 返回新对象
System.out.println(a);              // 10（a 没变）

// 正确
BigDecimal result = a.add(new BigDecimal("5"));    // 15
```

**所有运算方法都返回新对象**，原对象不变。**天然线程安全**。

**常见错误**：

```java
// ❌ 忘记接收返回值
BigDecimal total = BigDecimal.ZERO;
for (Order o : orders) {
    total.add(o.getAmount());       // 结果丢了！
}
System.out.println(total);          // 0

// ✅
for (Order o : orders) {
    total = total.add(o.getAmount());
}
```

### 2.8 常量

```java
BigDecimal.ZERO;        // 0
BigDecimal.ONE;         // 1
BigDecimal.TEN;         // 10
BigDecimal.TWO;         // 2（JDK 9+）
```

**`BigDecimal.ZERO` 的 scale 是 0**：

```java
BigDecimal.ZERO.equals(new BigDecimal("0.00"));    // false
BigDecimal.ZERO.compareTo(new BigDecimal("0.00")); // 0
```

### 2.9 常见运算示例

```java
// 加法
BigDecimal sum = list.stream()
    .map(Order::getAmount)
    .reduce(BigDecimal.ZERO, BigDecimal::add);

// 乘法（数量 × 单价）
BigDecimal total = price.multiply(BigDecimal.valueOf(quantity));

// 百分比（打 8 折）
BigDecimal discounted = price.multiply(new BigDecimal("0.8"))
    .setScale(2, RoundingMode.HALF_UP);

// 除法（分摊）
BigDecimal perPerson = total.divide(
    BigDecimal.valueOf(personCount), 2, RoundingMode.HALF_UP);

// 取最大值
BigDecimal max = list.stream().max(BigDecimal::compareTo).orElse(BigDecimal.ZERO);

// 绝对值
amount.abs();

// 取反
amount.negate();

// 幂运算
new BigDecimal("1.05").pow(10);     // 1.05^10（复利）
// 注意：pow 的指数是 int，且不支持负数（JDK 8 之前）

// 开方（JDK 9+）
new BigDecimal("2").sqrt(new MathContext(10));    // 1.414213562
```

---

## 3. 正确用法

### 3.1 金额计算的标准模式

**① 用最小货币单位（分）存整数**

```java
// ❌ 用元（小数）
BigDecimal price = new BigDecimal("19.99");

// ✅ 用分（整数）
long priceInCents = 1999;
```

**优点**：

- 避免所有精度问题
- 数据库用 `BIGINT`
- 计算快

**缺点**：

- 展示时要除以 100
- 不同货币的最小单位不同（日元没有小数）

**② 用 `BigDecimal` + 统一 scale**

```java
public record Money(BigDecimal amount, Currency currency) {
    public Money {
        Objects.requireNonNull(amount);
        Objects.requireNonNull(currency);
        // 统一 scale 为货币的小数位数
        amount = amount.setScale(currency.getDefaultFractionDigits(), RoundingMode.HALF_UP);
    }

    public Money add(Money other) {
        requireSameCurrency(other);
        return new Money(amount.add(other.amount), currency);
    }

    public Money multiply(BigDecimal factor) {
        return new Money(amount.multiply(factor), currency);
    }

    public boolean isZero() {
        return amount.compareTo(BigDecimal.ZERO) == 0;
    }

    private void requireSameCurrency(Money other) {
        if (!currency.equals(other.currency)) {
            throw new IllegalArgumentException(
                "货币不同：" + currency + " vs " + other.currency);
        }
    }
}
```

**`Currency.getDefaultFractionDigits()`**：

```java
Currency.getInstance("CNY").getDefaultFractionDigits();    // 2
Currency.getInstance("JPY").getDefaultFractionDigits();    // 0
Currency.getInstance("USD").getDefaultFractionDigits();    // 2
Currency.getInstance("KWD").getDefaultFractionDigits();    // 3（科威特第纳尔）
```

**这是「正确做法」的核心**：**scale 由货币决定，不是硬编码 2**。

**③ 数据库映射**

```sql
-- ✅ 用 DECIMAL（精确十进制）
amount DECIMAL(19, 4) NOT NULL COMMENT '金额，4 位小数'
```

**`DECIMAL` 的精度选择**：

| 场景 | 类型 | 范围 |
|---|---|---|
| 一般金额 | `DECIMAL(19, 4)` | ±999,999,999,999,999.9999 |
| 简单金额 | `DECIMAL(12, 2)` | ±9,999,999,999.99 |
| 汇率 | `DECIMAL(19, 8)` | 高精度 |
| 百分比 | `DECIMAL(5, 4)` | 0.0000 ~ 9.9999 |

**为什么用 4 位小数**：

- **中间计算需要更高精度**（如 0.3333 × 3 = 0.9999，再舍入到 0.01 得 1.00）
- **汇率换算**需要更多位
- **最终展示时再舍入到 2 位**

**⚠️ 绝对不要用 `FLOAT` / `DOUBLE` 存金额**：

```sql
-- ❌ 灾难
amount DOUBLE;
-- 存 0.1 实际存 0.1000000000000000055511151231257827
-- 累加 100 万次会有可见误差
```

**JDBC 映射**：

```java
// ✅ 直接用 BigDecimal
ps.setBigDecimal(1, money.amount());
BigDecimal amount = rs.getBigDecimal("amount");
```

**JPA 映射**：

```java
@Entity
public class Order {
    @Column(precision = 19, scale = 4, nullable = false)
    private BigDecimal amount;
}
```

**`@Column` 的 `precision` / `scale` 必须写**（否则 Hibernate 默认 `numeric(19,2)`，可能截断）。

**MyBatis 映射**：

```xml
<result column="amount" property="amount" jdbcType="DECIMAL"/>
```

**MyBatis 默认用 `BigDecimal` 映射 `DECIMAL`**，安全。

### 3.2 舍入的统一策略

**问题**：一笔订单涉及多次计算，每次舍入会累积误差。

```java
// ❌ 每步都舍入
BigDecimal price = new BigDecimal("19.99");
BigDecimal taxRate = new BigDecimal("0.13");
BigDecimal tax = price.multiply(taxRate).setScale(2, RoundingMode.HALF_UP);    // 2.60
BigDecimal total = price.add(tax);                                              // 22.59

// 如果先算总价再舍入
BigDecimal totalRaw = price.multiply(BigDecimal.ONE.add(taxRate));              // 22.5887
BigDecimal total2 = totalRaw.setScale(2, RoundingMode.HALF_UP);                 // 22.59
// 恰好相同，但换个数就可能不同
```

**规则**：

> **中间计算保持高精度（不 setScale），只在「最终结果」和「必须落账的金额」处舍入。**

**实践**：

```java
public record OrderLine(BigDecimal unitPrice, int quantity, BigDecimal taxRate) {
    // 中间结果不舍入
    public BigDecimal subtotal() {
        return unitPrice.multiply(BigDecimal.valueOf(quantity));
    }

    public BigDecimal tax() {
        return subtotal().multiply(taxRate);
    }

    public BigDecimal total() {
        return subtotal().add(tax());
    }

    // 只有「落账金额」才舍入
    public BigDecimal payableAmount() {
        return total().setScale(2, RoundingMode.HALF_UP);
    }
}
```

**另一个关键点：舍入的「顺序」影响结果**

```java
// 三个 0.335 各舍入到 2 位，再相加
0.34 + 0.34 + 0.34 = 1.02

// 先相加再舍入
0.335 × 3 = 1.005 → 1.01
```

**差 0.01**。**财务对账时这是致命的**。

**规则**：**在业务文档里明确「舍入发生在哪一步」**。

### 3.3 分摊算法（不能丢分）

**问题**：100 元分给 3 个人，每人 33.33，还剩 0.01 元。

```java
// ❌ 简单除法
BigDecimal per = total.divide(BigDecimal.valueOf(3), 2, RoundingMode.HALF_UP);
// 33.33 × 3 = 99.99，少 0.01

// ✅ 最后一个人补差
public static List<BigDecimal> split(BigDecimal total, int parts) {
    if (parts <= 0) throw new IllegalArgumentException("parts 必须 > 0");

    BigDecimal per = total.divide(BigDecimal.valueOf(parts), 2, RoundingMode.DOWN);
    List<BigDecimal> result = new ArrayList<>(parts);

    BigDecimal allocated = BigDecimal.ZERO;
    for (int i = 0; i < parts - 1; i++) {
        result.add(per);
        allocated = allocated.add(per);
    }
    result.add(total.subtract(allocated));      // 最后一份 = 总额 - 已分配

    return result;
}

// 验证
List<BigDecimal> parts = split(new BigDecimal("100.00"), 3);
// [33.33, 33.33, 33.34]
// sum = 100.00 ✅
```

**关键点**：

1. **用 `RoundingMode.DOWN`**（保证不会分超）
2. **最后一份 = 总额 - 前面之和**（消除误差）
3. **必须断言 `sum == total`**

**更严谨的实现（带断言）**：

```java
public static List<BigDecimal> split(BigDecimal total, int parts) {
    BigDecimal per = total.divide(BigDecimal.valueOf(parts), 2, RoundingMode.DOWN);
    List<BigDecimal> result = new ArrayList<>(parts);

    BigDecimal allocated = BigDecimal.ZERO;
    for (int i = 0; i < parts - 1; i++) {
        result.add(per);
        allocated = allocated.add(per);
    }
    BigDecimal last = total.subtract(allocated);
    result.add(last);

    // 断言：总和必须等于原额
    BigDecimal check = result.stream().reduce(BigDecimal.ZERO, BigDecimal::add);
    if (check.compareTo(total) != 0) {
        throw new IllegalStateException("分摊失败：" + check + " != " + total);
    }
    return result;
}
```

**按比例分摊（更复杂）**：

```java
/** 按权重分摊，保证总和不变 */
public static List<BigDecimal> allocateByWeight(BigDecimal total,
                                                List<BigDecimal> weights) {
    BigDecimal totalWeight = weights.stream()
            .reduce(BigDecimal.ZERO, BigDecimal::add);

    List<BigDecimal> result = new ArrayList<>(weights.size());
    BigDecimal allocated = BigDecimal.ZERO;

    for (int i = 0; i < weights.size() - 1; i++) {
        BigDecimal share = total.multiply(weights.get(i))
                .divide(totalWeight, 2, RoundingMode.DOWN);
        result.add(share);
        allocated = allocated.add(share);
    }
    result.add(total.subtract(allocated));

    return result;
}
```

**这是「最大余数法」的简化版**。更严格的实现需要按余数排序分配，但「最后一份补差」在大多数场景够用。

### 3.4 布隆/费率计算

```java
// 手续费：0.6%，最低 1 元，最高 50 元
public BigDecimal calculateFee(BigDecimal amount) {
    BigDecimal fee = amount.multiply(new BigDecimal("0.006"))
            .setScale(2, RoundingMode.HALF_UP);

    if (fee.compareTo(new BigDecimal("1.00")) < 0) {
        return new BigDecimal("1.00");
    }
    if (fee.compareTo(new BigDecimal("50.00")) > 0) {
        return new BigDecimal("50.00");
    }
    return fee;
}
```

**注意**：

- **先算再舍入**，不要在乘法中间舍入
- **边界比较用 `compareTo`**
- **返回值的 scale 要统一**

### 3.5 百分比与利率

```java
// 年化利率 3.85%，按日计息（一年 365 天）
BigDecimal annualRate = new BigDecimal("0.0385");
BigDecimal dailyRate = annualRate.divide(new BigDecimal("365"), 10, RoundingMode.HALF_UP);
// 0.0001054794（保留 10 位）

BigDecimal interest = principal.multiply(dailyRate)
        .multiply(BigDecimal.valueOf(days))
        .setScale(2, RoundingMode.HALF_UP);
```

**关键**：**中间结果保留高精度**（10 位），**最终才舍入到 2 位**。

**如果中间就舍入到 2 位**：

```java
// ❌ 日利率舍入到 2 位 → 0.00
BigDecimal dailyRate = annualRate.divide(new BigDecimal("365"), 2, RoundingMode.HALF_UP);
// 0.0001 → 0.00 → 利息永远是 0
```

**这是金额计算的经典错误**。

### 3.6 与 `double` 的边界

```java
// ❌ DTO 用 double
public record OrderDto(double amount) { }

// ✅ DTO 用 BigDecimal
public record OrderDto(BigDecimal amount) { }
```

**如果必须用 `double`（如某些第三方接口）**：

```java
// double → BigDecimal（用 valueOf，不用构造方法）
BigDecimal bd = BigDecimal.valueOf(d);

// BigDecimal → double（明确知道会丢精度）
double d = bd.doubleValue();
```

**JSON 的坑**：

```json
{"amount": 0.1}
```

```java
// ❌ 如果 DTO 是 double
public record Dto(double amount) { }        // 0.1 变成 0.1000000000000000055...

// ✅ 如果 DTO 是 BigDecimal
public record Dto(BigDecimal amount) { }    // 精确 0.1
```

**Jackson 默认对 `BigDecimal` 字段用 `BigDecimal(String)`**，所以安全。

**但要注意 `USE_BIG_DECIMAL_FOR_FLOATS`**：

```java
// 如果 JSON 里有任意浮点数（如 Map<String, Object>）
mapper.enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS);
// 否则会变成 Double，丢失精度
```

### 3.7 性能考虑

**`BigDecimal` 比 `double` 慢很多**：

| 操作 | `double` | `BigDecimal` | 倍数 |
|---|---|---|---|
| 加法 | ~1 ns | ~50 ns | 50× |
| 乘法 | ~1 ns | ~100 ns | 100× |
| `toString` | ~10 ns | ~200 ns | 20× |

**优化建议**：

```java
// ① 用常量避免重复创建
private static final BigDecimal RATE = new BigDecimal("0.13");

// ② 用 long 表示分，只在展示时转 BigDecimal
long amountInCents = 1999;
BigDecimal display = BigDecimal.valueOf(amountInCents, 2);    // 19.99

// ③ 批量计算用 stream 的 reduce
BigDecimal total = list.stream().map(Order::getAmount)
        .reduce(BigDecimal.ZERO, BigDecimal::add);
```

**`BigDecimal.valueOf(long, int)`**：

```java
BigDecimal.valueOf(1999, 2);        // 19.99（1999 × 10^-2）
BigDecimal.valueOf(1999, 0);        // 1999
```

**这是「分 → 元」的最快转换**。

---

## 4. 版本对照

| 特性 | 版本 | 说明 |
|---|---|---|
| `BigDecimal` | 1.1 | 初始版本 |
| `RoundingMode` 枚举 | **JDK 5** | 替代 `int` 常量（`ROUND_HALF_UP`） |
| `BigDecimal.TWO` | **JDK 9** | 新增常量 |
| `BigDecimal.sqrt()` | **JDK 9** | 开方 |
| `BigDecimal.stripTrailingZeros` 修复 | JDK 8 | `0.00` → `0` |
| `MathContext` | 1.5 | 精度 + 舍入模式封装 |
| `intCompact` 优化 | JDK 8 | 小数值用 `long` 存储（JDK 9+ 移除） |

**`RoundingMode` 替代旧常量**：

```java
// ❌ JDK 5 之前
bd.setScale(2, BigDecimal.ROUND_HALF_UP);       // 已废弃

// ✅ JDK 5+
bd.setScale(2, RoundingMode.HALF_UP);
```

**`BigDecimal` 的 `intCompact`（JDK 8 特有）**：

JDK 8 的 `BigDecimal` 有 `long intCompact` 字段，当数值能放进 `long` 时用它，避免 `BigInteger` 开销。**JDK 9 移除了这个优化**（因为 `BigInteger` 本身也优化了）。

---

## 5. 对比与选型

### 5.1 `double` vs `BigDecimal` vs `long`（分）

| | `double` | `BigDecimal` | `long`（分） |
|---|---|---|---|
| 精度 | ❌ 二进制浮点 | ✅ 十进制精确 | ✅ 整数精确 |
| 性能 | ✅✅✅ | ⚠️ 慢 50~100 倍 | ✅✅✅ |
| 内存 | 8 字节 | ~40 字节 | 8 字节 |
| 可读性 | ✅ | ✅ | ❌（要除 100） |
| 除法 | ✅ | ⚠️ 需指定舍入 | ⚠️ 需处理余数 |
| 小数位 | 任意 | 任意 | 固定 2 位 |
| 适用 | **科学计算、图形** | **金额、费率** | **高频交易、游戏币** |

**选择**：

```java
// 金额、税率、汇率 → BigDecimal
BigDecimal amount = new BigDecimal("19.99");

// 科学计算、图形、统计 → double
double distance = Math.sqrt(dx * dx + dy * dy);

// 高频、大数量、固定 2 位 → long（分）
long priceInCents = 1999;
```

### 5.2 `BigDecimal` vs `BigInteger`

| | `BigDecimal` | `BigInteger` |
|---|---|---|
| 小数 | ✅ | ❌ |
| 精度 | 十进制 scale | 整数 |
| 适用 | 金额 | 大整数（加密、阶乘） |

**`BigDecimal` 内部用 `BigInteger` 存非标度值**。

### 5.3 `setScale` vs `round(MathContext)`

| | `setScale(scale, mode)` | `round(MathContext)` |
|---|---|---|
| 控制 | 小数位数 | 有效数字位数 |
| 用途 | 金额（2 位小数） | 科学计算（有效数字） |

```java
// 金额：2 位小数
bd.setScale(2, RoundingMode.HALF_UP);

// 科学：3 位有效数字
bd.round(new MathContext(3, RoundingMode.HALF_UP));
```

### 5.4 数据库类型对比

| 类型 | 精度 | 范围 | 适用 |
|---|---|---|---|
| `DECIMAL(p,s)` | ✅ 精确 | 依 p | **金额** |
| `NUMERIC(p,s)` | ✅ 精确 | 依 p | 同 `DECIMAL` |
| `FLOAT` | ❌ 近似 | 大 | 科学计算 |
| `DOUBLE` | ❌ 近似 | 大 | 科学计算 |
| `BIGINT` | ✅ 精确 | ±9.2×10^18 | 金额（分） |

**MySQL 中 `DECIMAL` 与 `NUMERIC` 等价**。

---

## 6. 常见坑

### 坑 1：`new BigDecimal(double)`

```java
new BigDecimal(0.1);        // 0.1000000000000000055511151231257827...
BigDecimal.valueOf(0.1);    // 0.1 ✅
new BigDecimal("0.1");      // 0.1 ✅
```

### 坑 2：`equals` 比较金额

```java
new BigDecimal("1.0").equals(new BigDecimal("1.00"));     // false
new BigDecimal("1.0").compareTo(new BigDecimal("1.00")) == 0;    // true ✅
```

### 坑 3：`divide` 不指定舍入模式

```java
new BigDecimal("1").divide(new BigDecimal("3"));    // 💥 ArithmeticException
new BigDecimal("1").divide(new BigDecimal("3"), 2, RoundingMode.HALF_UP);    // ✅
```

### 坑 4：忘记接收返回值

```java
BigDecimal total = BigDecimal.ZERO;
total.add(amount);          // ❌ 结果丢弃
total = total.add(amount);  // ✅
```

### 坑 5：`BigDecimal` 做 `HashMap` key

```java
Map<BigDecimal, String> map = new HashMap<>();
map.put(new BigDecimal("1.0"), "a");
map.get(new BigDecimal("1.00"));    // null！
```

**修**：统一 `setScale`，或用 `TreeMap`。

### 坑 6：`stripTrailingZeros` 后 `toString` 变科学计数法

```java
new BigDecimal("100").stripTrailingZeros().toString();      // "1E+2"
new BigDecimal("100").stripTrailingZeros().toPlainString(); // "100" ✅
```

### 坑 7：`scale` 为负导致的意外

```java
BigDecimal bd = new BigDecimal("1E+3");
bd.scale();         // -3
bd.intValue();      // 1000
bd.toPlainString(); // "1000"
```

**从 JSON 反序列化的 `1E+3` 会得到 `scale = -3`**。

### 坑 8：`BigDecimal.ZERO` 的 scale 是 0

```java
BigDecimal.ZERO.equals(new BigDecimal("0.00"));    // false
```

**修**：用 `compareTo`。

### 坑 9：`double` 转 `BigDecimal` 用构造方法

```java
double d = 0.1;
new BigDecimal(d);              // ❌ 0.1000000000000000055511151231257827
BigDecimal.valueOf(d);          // ✅ 0.1
```

### 坑 10：`BigDecimal` 与 `float`

```java
new BigDecimal(0.1f);           // ❌ 0.100000001490116119384765625
```

**`float` 精度更低，问题更严重**。

### 坑 11：`compareTo` 返回值的误用

```java
// ❌ 不要用 == 1 / == -1
if (a.compareTo(b) == 1) { }        // 可能返回 2、5 等任意正数

// ✅ 用 > 0 / < 0 / == 0
if (a.compareTo(b) > 0) { }
```

**`compareTo` 的契约**：返回负数、0、正数，**不保证是 -1/0/1**。

### 坑 12：`setScale` 不指定舍入模式

```java
new BigDecimal("1.234").setScale(2);    // 💥 ArithmeticException（会丢精度）
new BigDecimal("1.234").setScale(2, RoundingMode.HALF_UP);    // 1.23 ✅
```

**例外**：如果 `setScale` 只是加 0，不会抛异常。

```java
new BigDecimal("1.2").setScale(4);      // ✅ 1.2000（不丢精度）
```

### 坑 13：`toString` 用于展示

```java
new BigDecimal("1E+3").toString();      // "1E+3"
```

**修**：用 `toPlainString()`。

### 坑 14：`BigDecimal` 与 `0.0` 的比较

```java
BigDecimal amount = ...;
if (amount == BigDecimal.ZERO) { }              // ❌ 引用比较
if (amount.equals(BigDecimal.ZERO)) { }         // ❌ scale 问题
if (amount.compareTo(BigDecimal.ZERO) == 0) { } // ✅
```

### 坑 15：数据库 `DECIMAL` 精度不足

```sql
-- DECIMAL(10, 2)：最大 99,999,999.99
amount DECIMAL(10, 2);
-- 存 100,000,000.00 → 溢出报错
```

**规则**：**金额列至少 `DECIMAL(19, 4)`**。

### 坑 16：`BigDecimal` 的 `hashCode` 与 `equals` 一致

**实际上是一致的**（都基于 `intVal` + `scale`），但因为 `equals` 要求 scale 相同，所以 `1.0` 和 `1.00` 的 `hashCode` **不同**。

```java
new BigDecimal("1.0").hashCode() == new BigDecimal("1.00").hashCode();    // false
```

**这符合 `equals`/`hashCode` 契约**（`equals` 为 false 时 `hashCode` 可以不同）。

### 坑 17：`BigDecimal` 的 `pow` 指数不能为负

```java
new BigDecimal("2").pow(-1);    // 💥 ArithmeticException（JDK 8）
// JDK 9+ 也不支持
```

**修**：用 `divide`。

```java
BigDecimal.ONE.divide(new BigDecimal("2"), 10, RoundingMode.HALF_UP);    // 0.5
```

### 坑 18：`MathContext` 的默认精度

```java
new BigDecimal("1.234567890123456789012345678901234567890");
// 不受限制（任意精度）

new BigDecimal("1.234567890123456789012345678901234567890", MathContext.DECIMAL64);
// 限制到 16 位有效数字
```

**`MathContext.DECIMAL64` 是 IEEE 754 decimal64**（16 位有效数字），`DECIMAL128` 是 34 位。

**默认 `MathContext.UNLIMITED`**（不限制）。

### 坑 19：`BigDecimal` 的字符串解析

```java
new BigDecimal("1,000.50");     // 💥 NumberFormatException（逗号）
new BigDecimal(" 1.5 ");        // 💥 NumberFormatException（空格）
new BigDecimal("");             // 💥 NumberFormatException
new BigDecimal(null);           // 💥 NullPointerException
```

**从用户输入解析要先清洗**：

```java
public static BigDecimal parseAmount(String input) {
    if (input == null || input.isBlank()) {
        throw new IllegalArgumentException("金额不能为空");
    }
    String cleaned = input.trim()
            .replace(",", "")
            .replace("¥", "")
            .replace("$", "");
    try {
        return new BigDecimal(cleaned);
    } catch (NumberFormatException e) {
        throw new IllegalArgumentException("金额格式错误：" + input, e);
    }
}
```

**注意 `1.5E3` 是合法的**（科学计数法），可能不是预期的。

### 坑 20：`BigDecimal` 序列化到 Redis

```java
// ❌ 用 JDK 序列化
redisTemplate.opsForValue().set("amount", new BigDecimal("19.99"));
// 反序列化后 scale 可能丢失（取决于序列化器）

// ✅ 用 String 序列化
redisTemplate.opsForValue().set("amount", amount.toPlainString());
BigDecimal back = new BigDecimal(redisTemplate.opsForValue().get("amount"));
```

**JSON 序列化器也一样**：

```java
// Jackson 序列化 BigDecimal
{"amount": 19.99}       // 数字（可能被前端当 double）
{"amount": "19.99"}     // 字符串（安全）

// 配置金额序列化为字符串
mapper.configOverride(BigDecimal.class)
    .setFormat(JsonFormat.Value.forShape(JsonFormat.Shape.STRING));
```

**为什么**：**JavaScript 的 `Number` 是双精度浮点**，`19.99` 在前端会变成 `19.989999999999998`。

**规则**：**金额传给前端时用字符串**。

---

## 7. 自测

### 概念问

**Q1：`new BigDecimal(0.1)` 和 `new BigDecimal("0.1")` 有什么区别？为什么？**

<details>
<summary>参考答案</summary>

| | `new BigDecimal(0.1)` | `new BigDecimal("0.1")` |
|---|---|---|
| 输入 | `double` 字面量 0.1 | 字符串 "0.1" |
| 结果 | 0.1000000000000000055511151231257827... | 0.1 |
| `scale` | 55 | 1 |
| 精度 | 精确反映 `double` 的误差 | 精确的十进制 0.1 |

**原因**：

**`double` 的 0.1 本身就不精确**：

```java
0.1 的 IEEE 754 表示：
符号位 0
指数   -4（实际指数 -4，偏移后 1019）
尾数   1.1001100110011001100110011001100110011001100110011010（53 位）

值 = 1.600000000000000088817841970012523233890533447265625 × 2^-4
   = 0.1000000000000000055511151231257827021181583404541015625
```

**`new BigDecimal(double)` 的契约**（Javadoc 原话）：

> **This constructor ... is provided for the sake of completeness, but is generally not recommended.**
> **The results of this constructor can be somewhat unpredictable.**

**`new BigDecimal("0.1")` 的行为**：

字符串 "0.1" 被解析为 `intVal = 1, scale = 1`，**精确表示 0.1**。

**`BigDecimal.valueOf(0.1)` 为什么也对**：

```java
public static BigDecimal valueOf(double val) {
    return new BigDecimal(Double.toString(val));
}
```

**`Double.toString(0.1)` 返回 `"0.1"`**（Java 规范要求返回「能唯一区分该 double 的最短字符串」）。

**所以 `valueOf` 走的是字符串路径**。

**对比**：

```java
new BigDecimal(0.1).toString();
// "0.1000000000000000055511151231257827021181583404541015625"

BigDecimal.valueOf(0.1).toString();
// "0.1"

new BigDecimal("0.1").toString();
// "0.1"
```

**`valueOf` 的局限**：

```java
BigDecimal.valueOf(0.1 + 0.2);
// "0.30000000000000004"（因为 0.1+0.2 在 double 阶段就错了）
```

**规则**：

> **只要值经过了 `double` 运算，就无法挽救。必须从源头用 `BigDecimal`。**

**正确用法总结**：

```java
// ✅ 从字符串
new BigDecimal("0.1");

// ✅ 从 double（已知安全，如常量）
BigDecimal.valueOf(0.1);

// ⚠️ 从 double（有误差，但反映了真实的 double 值）
new BigDecimal(0.1);

// ✅ 从 int / long
new BigDecimal(100);
BigDecimal.valueOf(1999L);

// ✅ 从分转元
BigDecimal.valueOf(1999, 2);    // 19.99
```

</details>

**Q2：为什么 `BigDecimal` 的 `equals` 和 `compareTo` 不一致？这是设计缺陷吗？**

<details>
<summary>参考答案</summary>

**不是缺陷，是刻意的设计选择**。

**行为差异**：

```java
BigDecimal a = new BigDecimal("1.0");
BigDecimal b = new BigDecimal("1.00");

a.equals(b);        // false（scale 不同）
a.compareTo(b);     // 0（数值相同）
```

**`equals` 的实现**：

```java
public boolean equals(Object x) {
    if (!(x instanceof BigDecimal xDec)) return false;
    if (x == this) return true;
    if (this.scale != xDec.scale) return false;         // ← 关键
    return this.intVal.equals(xDec.intVal);
}
```

**`hashCode` 的实现**：

```java
public int hashCode() {
    // 基于 intVal 和 scale
    return 31 * intVal.hashCode() + scale;
}
```

**所以 `1.0` 和 `1.00` 的 `hashCode` 不同** → 符合 `equals`/`hashCode` 契约。

**为什么这样设计**：

**`BigDecimal` 是「精确的十进制表示」，scale 是它的一部分**。

```java
new BigDecimal("1.0");      // 表示 1.0（1 位小数）
new BigDecimal("1.00");     // 表示 1.00（2 位小数）
```

**在财务场景，这两个「不同」是有意义的**：

```java
// 金额列的精度是 2 位
new BigDecimal("1.00");     // 合法的金额
new BigDecimal("1.0");      // 精度不足的金额（可能是 bug）
```

**如果 `equals` 忽略 scale**：

```java
Set<BigDecimal> amounts = new HashSet<>();
amounts.add(new BigDecimal("1.0"));     // 精度不足
amounts.add(new BigDecimal("1.00"));    // 精度正确
// 如果 equals 忽略 scale，第二个会被「吞掉」
// → 无法检测到精度问题
```

**`compareTo` 的语义**：

```java
// 数值比较：1.0 == 1.00
a.compareTo(b) == 0;
```

**这是「数学意义上的相等」**。

**Javadoc 的说明**：

> **Note: care should be exercised if BigDecimal objects are used as keys in a SortedMap or elements in a SortedSet as BigDecimal's natural ordering is inconsistent with equals.**

**这与 `Comparable` 契约的「强烈建议一致」有冲突**（但不违反强制要求）。

**`Comparable` 契约原文**：

> **It is strongly recommended (though not required) that natural orderings be consistent with equals.**

**「strongly recommended」不是「required」**。

**受影响的集合**：

| 集合 | 用哪个 | 后果 |
|---|---|---|
| `HashSet` / `HashMap` | `equals` + `hashCode` | `1.0` 和 `1.00` 是**两个元素** |
| `TreeSet` / `TreeMap` | `compareTo` | `1.0` 和 `1.00` 是**一个元素**（后者被丢弃） |

**实践建议**：

```java
// ✅ 统一 scale 后再用
private static BigDecimal normalize(BigDecimal bd) {
    return bd.stripTrailingZeros().scale() < 0
            ? bd.setScale(0)
            : bd.stripTrailingZeros();
}

// 或者业务上统一到货币精度
private static final int SCALE = 2;
BigDecimal normalized = amount.setScale(SCALE, RoundingMode.HALF_UP);
```

**JDK 里其他「`equals` 与 `compareTo` 不一致」的类**：

- **`BigDecimal`**（scale 问题）
- **`java.sql.Timestamp`**（`nanos` 问题）
- **`java.util.concurrent.atomic.AtomicBoolean`**（不实现 `Comparable`）

**`Timestamp` 的著名 bug**：

```java
Date d = new Date(1000);
Timestamp t = new Timestamp(1000);

d.equals(t);    // true
t.equals(d);    // false  ← 不对称！
```

**这是真正的设计缺陷**（违反对称性）。`BigDecimal` 不算——因为 `equals` 和 `compareTo` 的**语义本来就不同**（一个是「精确表示相同」，一个是「数值相同」）。

</details>

**Q3：八种 `RoundingMode` 分别是什么？什么时候用哪个？**

<details>
<summary>参考答案</summary>

| 模式 | 规则 | 2.5 | -2.5 | 1.25（1 位） | 1.35（1 位） |
|---|---|---|---|---|---|
| `UP` | 远离零 | 3 | -3 | 1.3 | 1.4 |
| `DOWN` | 向零 | 2 | -2 | 1.2 | 1.3 |
| `CEILING` | 向 +∞ | 3 | -2 | 1.3 | 1.4 |
| `FLOOR` | 向 -∞ | 2 | -3 | 1.2 | 1.3 |
| `HALF_UP` | 四舍五入（远离零） | 3 | -3 | 1.3 | 1.4 |
| `HALF_DOWN` | 五舍（向零） | 2 | -2 | 1.2 | 1.3 |
| `HALF_EVEN` | 银行家舍入 | 2 | -2 | 1.2 | 1.4 |
| `UNNECESSARY` | 断言无需舍入 | 💥 | 💥 | 💥 | 💥 |

**注意 `HALF_EVEN` 在 1.25 和 1.35 的差异**：

```
1.25 → 1.2（2 是偶数）
1.35 → 1.4（4 是偶数）
```

**逐项说明**：

**`UP`（远离零）**：

```java
// 只要有小数就进 1（不管多少）
new BigDecimal("1.01").setScale(0, RoundingMode.UP);    // 2
new BigDecimal("1.99").setScale(0, RoundingMode.UP);    // 2
new BigDecimal("-1.01").setScale(0, RoundingMode.UP);   // -2
```

**用途**：**不能少收钱**（如服务费向上取整）。

**`DOWN`（向零）**：

```java
new BigDecimal("1.99").setScale(0, RoundingMode.DOWN);  // 1
new BigDecimal("-1.99").setScale(0, RoundingMode.DOWN); // -1
```

**用途**：**不能多收钱**（如优惠券抵扣）。

**`CEILING`（向正无穷）**：

```java
new BigDecimal("1.01").setScale(0, RoundingMode.CEILING);   // 2
new BigDecimal("-1.01").setScale(0, RoundingMode.CEILING);  // -1
```

**用途**：**取「不小于」的值**（如分页总页数）。

**`FLOOR`（向负无穷）**：

```java
new BigDecimal("1.99").setScale(0, RoundingMode.FLOOR);     // 1
new BigDecimal("-1.01").setScale(0, RoundingMode.FLOOR);    // -2
```

**用途**：**取「不大于」的值**（如可用余额）。

**`HALF_UP`（四舍五入）**：

```java
new BigDecimal("1.25").setScale(1, RoundingMode.HALF_UP);   // 1.3
new BigDecimal("1.24").setScale(1, RoundingMode.HALF_UP);   // 1.2
```

**用途**：**中国财务标准**（发票、账单）。

**`HALF_DOWN`（五舍六入）**：

```java
new BigDecimal("1.25").setScale(1, RoundingMode.HALF_DOWN); // 1.2
new BigDecimal("1.26").setScale(1, RoundingMode.HALF_DOWN); // 1.3
```

**用途**：少见，某些统计场景。

**`HALF_EVEN`（银行家舍入）**：

```java
new BigDecimal("1.25").setScale(1, RoundingMode.HALF_EVEN); // 1.2（2 偶）
new BigDecimal("1.35").setScale(1, RoundingMode.HALF_EVEN); // 1.4（4 偶）
new BigDecimal("1.251").setScale(1, RoundingMode.HALF_EVEN);// 1.3（不是正好 5）
```

**用途**：**IEEE 754 默认**，国际金融，大量数据统计（避免偏差）。

**`UNNECESSARY`（断言）**：

```java
new BigDecimal("1.20").setScale(1, RoundingMode.UNNECESSARY);   // 1.2 ✅（不丢精度）
new BigDecimal("1.25").setScale(1, RoundingMode.UNNECESSARY);   // 💥 ArithmeticException
```

**用途**：**断言「必须整除」**。

```java
// 分账必须精确
total.divide(parts, RoundingMode.UNNECESSARY);
// 如果不能整除 → 立刻发现问题，而不是悄悄舍入
```

**选择决策树**：

```
有明确业务规则吗？
├─ 是 → 按规则选
│   ├─ 四舍五入（中国财务）→ HALF_UP
│   ├─ 银行家舍入（国际）→ HALF_EVEN
│   ├─ 不能多收 → DOWN / FLOOR
│   └─ 不能少收 → UP / CEILING
└─ 否 → 默认 HALF_UP（中国场景）或 HALF_EVEN（国际/IEEE）
```

**必须避免的错误**：

```java
// ❌ 用 double 的舍入（Math.round 返回 long）
long rounded = Math.round(1.5);     // 2（HALF_UP）

// ❌ 不指定舍入模式
bd.setScale(2);                     // 可能抛异常

// ❌ 用已废弃的 int 常量
bd.setScale(2, BigDecimal.ROUND_HALF_UP);   // 已废弃
```

**`HALF_UP` vs `HALF_EVEN` 的实际影响**：

假设有 100 万笔金额，都是 `x.xx5`：

| 模式 | 舍入后总和 | 误差 |
|---|---|---|
| `HALF_UP` | 偏高约 5000 | +5000（系统性偏差） |
| `HALF_EVEN` | 基本无偏 | ~0 |

**这就是为什么国际金融标准用 `HALF_EVEN`**。

**但中国的《企业会计准则》要求「四舍五入」**，所以国内系统用 `HALF_UP`。

**文档里必须写清用哪个**。

</details>

### 对比问

**Q4：金额用 `BigDecimal` 还是用 `long`（分）？**

<details>
<summary>参考答案</summary>

**两者都能保证精度，选择取决于场景**。

| | `BigDecimal` | `long`（分） |
|---|---|---|
| 精度 | ✅ 任意小数位 | ✅ 固定 2 位 |
| 性能 | ⚠️ 慢 50~100× | ✅ 快 |
| 内存 | ~40 字节 | 8 字节 |
| 除法 | ✅ 支持（需舍入） | ⚠️ 需手动处理余数 |
| 多币种 | ✅ 支持（JPY 0 位、KWD 3 位） | ❌ 需额外字段 |
| 可读性 | ✅ `19.99` | ❌ `1999` |
| 溢出 | 不会（任意精度） | ⚠️ `long` 上限 ±9.2×10^18 分 |
| 数据库 | `DECIMAL(19,4)` | `BIGINT` |

**`long`（分）的优势**：

```java
long price = 1999;              // 19.99 元
long total = price * quantity;  // 快速乘法（注意溢出）
```

**`long` 的溢出风险**：

```
long 上限 = 9,223,372,036,854,775,807 分
         = 92,233,720,368,547,758.07 元
         ≈ 9.2 京元（9223 万亿元）
```

**实际上很难溢出**，但**乘法可能溢出**：

```java
long price = 1_000_000_00L;     // 100 万元（1 亿分）
long quantity = 100_000;
long total = price * quantity;  // 1e15 分 = 10 万亿元，OK

// 但如果 price = 1e10 分（1 亿元） × quantity = 1e10
// → 1e20，超过 long 上限 → 溢出
```

**`long` 的除法问题**：

```java
long total = 10000;      // 100.00 元
long parts = 3;
long per = total / parts;    // 3333（33.33 元）
long remainder = total % parts;    // 1（0.01 元）

// 需要手动分配余数
```

**`BigDecimal` 的优势**：

```java
BigDecimal total = new BigDecimal("100.00");
BigDecimal per = total.divide(BigDecimal.valueOf(3), 2, RoundingMode.DOWN);
// 33.33
// 但同样要处理余数
```

**两者在「除法」上都需要手动处理余数**。

**选择建议**：

| 场景 | 选择 |
|---|---|
| **普通业务系统**（电商、SaaS） | **`BigDecimal`** |
| **高频交易、撮合引擎** | `long`（性能关键） |
| **游戏币、积分** | `long`（整数语义） |
| **多币种** | `BigDecimal` |
| **需要 3 位以上小数**（汇率、利率） | `BigDecimal` |
| **需要中间高精度计算** | `BigDecimal` |

**混合方案（推荐）**：

```java
// 存储和计算用 long（分），展示和复杂计算用 BigDecimal
public record Money(long cents) {
    public BigDecimal toYuan() {
        return BigDecimal.valueOf(cents, 2);
    }

    public static Money fromYuan(BigDecimal yuan) {
        return new Money(yuan.movePointRight(2)
                .setScale(0, RoundingMode.HALF_UP)
                .longValueExact());
    }

    public Money add(Money other) {
        return new Money(Math.addExact(cents, other.cents));    // 溢出检查
    }

    public Money multiply(long factor) {
        return new Money(Math.multiplyExact(cents, factor));
    }
}
```

**`Math.addExact` / `multiplyExact`**：

```java
Math.addExact(Long.MAX_VALUE, 1);       // 💥 ArithmeticException（溢出）
Math.multiplyExact(Long.MAX_VALUE, 2);  // 💥 ArithmeticException
```

**比 `+` / `*` 安全**（溢出时抛异常，而不是静默回绕）。

**`movePointRight` / `movePointLeft`**：

```java
new BigDecimal("19.99").movePointRight(2);     // 1999
new BigDecimal("1999").movePointLeft(2);       // 19.99
```

**这比 `multiply(BigDecimal.valueOf(100))` 更清晰**（只改 scale，无精度问题）。

**`longValueExact()`**：

```java
new BigDecimal("19.99").longValueExact();       // 💥 ArithmeticException（有小数）
new BigDecimal("1999").longValueExact();        // 1999 ✅
new BigDecimal("19.99").setScale(0, RoundingMode.HALF_UP).longValueExact();    // 20
```

**`longValueExact` 在「有小数」或「溢出」时抛异常**，比 `longValue()` 安全。

**最终建议**：

> **绝大多数业务系统用 `BigDecimal` + `DECIMAL(19,4)`。**
> **只有在「每秒百万级计算」时，才考虑 `long`（分）。**
> **不要过早优化——`BigDecimal` 的 50 纳秒在业务系统里可以忽略。**

**性能实测**（100 万次加法）：

| 类型 | 耗时 |
|---|---|
| `long` | ~2 ms |
| `BigDecimal` | ~80 ms |
| `double` | ~1 ms |

**80 ms 对一次 HTTP 请求（通常 50~500 ms）来说可以忽略**。

</details>

**Q5：为什么 `BigDecimal` 的 `divide` 必须指定舍入模式？**

<details>
<summary>参考答案</summary>

**因为 `BigDecimal` 是「精确表示」，不能自动舍入——否则就失去了它的意义**。

**`divide` 的三种情况**：

**① 能整除 → 返回精确结果**

```java
new BigDecimal("10").divide(new BigDecimal("2"));    // 5 ✅
new BigDecimal("10").divide(new BigDecimal("4"));    // 2.5 ✅
new BigDecimal("1").divide(new BigDecimal("8"));     // 0.125 ✅
```

**② 无限循环 → 抛异常**

```java
new BigDecimal("1").divide(new BigDecimal("3"));
// 💥 ArithmeticException: Non-terminating decimal expansion;
//    no exact representable decimal result.
```

**③ 结果精度超出 `MathContext` → 按 `MathContext` 舍入**

```java
// 不指定 MathContext 时，MathContext 是 UNLIMITED
// → 无限精度 → 无法表示无限循环 → 抛异常
```

**为什么 `BigDecimal` 不能「自动猜」精度**：

**因为精度是业务决策，不是技术决策**。

```java
// 1/3 应该保留几位？
new BigDecimal("1").divide(new BigDecimal("3"), 2, RoundingMode.HALF_UP);    // 0.33
new BigDecimal("1").divide(new BigDecimal("3"), 10, RoundingMode.HALF_UP);   // 0.3333333333
new BigDecimal("1").divide(new BigDecimal("3"), 20, RoundingMode.HALF_UP);   // 0.33333333333333333333
```

**每个都是「正确」的，取决于业务需求**。

**如果 `BigDecimal` 自动选一个（比如 2 位）**：

```java
// 假设默认 2 位
BigDecimal rate = BigDecimal.ONE.divide(new BigDecimal("365"));    // 0.00
// 日利率变成 0 → 利息永远是 0 → 静默的业务错误
```

**这比抛异常更危险**。

**对比 `double`**：

```java
1.0 / 3.0;      // 0.3333333333333333（静默截断到 16 位）
```

**`double` 的「静默」正是它的问题**——用户不知道精度丢在哪。

**`BigDecimal` 的设计哲学**：

> **精确计算要么成功，要么明确失败。绝不静默降级。**

**三种 `divide` 重载**：

```java
// ① 精确除法（不能整除则抛异常）
divide(BigDecimal divisor);

// ② 精确除法 + MathContext（按有效数字舍入）
divide(BigDecimal divisor, MathContext mc);

// ③ 指定 scale + 舍入模式（按小数位舍入）
divide(BigDecimal divisor, int scale, RoundingMode roundingMode);
```

**② 与 ③ 的区别**：

```java
BigDecimal a = new BigDecimal("12345");
BigDecimal b = new BigDecimal("7");

// ③ 按小数位：2 位
a.divide(b, 2, RoundingMode.HALF_UP);       // 1763.57

// ② 按有效数字：2 位
a.divide(b, new MathContext(2, RoundingMode.HALF_UP));    // 1.8E+3（1800）
```

**② 是「科学计算」语义，③ 是「金额」语义**。

**金额场景永远用 ③**。

**推荐写法**：

```java
// ✅ 常量定义精度
private static final int MONEY_SCALE = 2;
private static final RoundingMode MONEY_ROUNDING = RoundingMode.HALF_UP;

BigDecimal perPerson = total.divide(BigDecimal.valueOf(count), MONEY_SCALE, MONEY_ROUNDING);
```

**⚠️ 注意 `divide(int)` 的陷阱**：

```java
// ❌ 这个不是「保留 2 位」！
new BigDecimal("10").divide(new BigDecimal("3"), 2);
// 实际上：divide(BigDecimal, RoundingMode) 不存在
// 这个调用是 divide(BigDecimal, int scale) —— 不存在这个重载
// 编译错误
```

**实际上 `divide(BigDecimal, int)` 不存在**，必须三个参数。

**但 `setScale(int)` 存在**（等价于 `setScale(scale, RoundingMode.UNNECESSARY)`）：

```java
new BigDecimal("1.20").setScale(1);     // ✅ 1.2（不丢精度）
new BigDecimal("1.25").setScale(1);     // 💥 ArithmeticException
```

**规则**：

> **`setScale` 和 `divide` 只要可能丢精度，就必须显式指定 `RoundingMode`。**

**一个反例：`divide` 后 `setScale`**：

```java
// ⚠️ 这样写浪费了一次高精度计算
BigDecimal result = a.divide(b, 20, RoundingMode.HALF_UP)     // 先算 20 位
        .setScale(2, RoundingMode.HALF_UP);                    // 再舍到 2 位

// ✅ 直接一步
BigDecimal result = a.divide(b, 2, RoundingMode.HALF_UP);
```

**除非**：**你需要「先高精度再舍入」以减小误差**。

**举例**：

```java
// 1/3 × 3
BigDecimal one = BigDecimal.ONE;
BigDecimal three = new BigDecimal("3");

// ① 先舍到 2 位再乘
one.divide(three, 2, RoundingMode.HALF_UP).multiply(three);
// 0.33 × 3 = 0.99  ← 少了 0.01

// ② 先算 20 位再乘再舍
one.divide(three, 20, RoundingMode.HALF_UP).multiply(three)
   .setScale(2, RoundingMode.HALF_UP);
// 0.99999999999999999999 × ... → 1.00 ✅
```

**这就是「中间保持高精度」的意义**。

</details>

### 场景问

**Q6：一个订单有 3 个商品，总价 100.00 元，用了 10 元优惠券，要按商品金额比例分摊优惠。怎么写？**

<details>
<summary>参考答案</summary>

**难点**：**分摊后各项之和必须精确等于优惠金额**（不能多 1 分也不能少 1 分）。

```java
public record OrderItem(String sku, BigDecimal amount) { }

public record DiscountAllocation(String sku, BigDecimal discount) { }

/**
 * 按金额比例分摊折扣，保证总和精确等于 discount。
 */
public static List<DiscountAllocation> allocate(
        BigDecimal discount,
        List<OrderItem> items) {

    BigDecimal total = items.stream()
            .map(OrderItem::amount)
            .reduce(BigDecimal.ZERO, BigDecimal::add);

    if (total.compareTo(BigDecimal.ZERO) == 0) {
        throw new IllegalArgumentException("订单金额为 0，无法分摊");
    }

    List<DiscountAllocation> result = new ArrayList<>(items.size());
    BigDecimal allocated = BigDecimal.ZERO;

    // 前 n-1 项按比例分摊（向下取整，保证不超分）
    for (int i = 0; i < items.size() - 1; i++) {
        OrderItem item = items.get(i);
        BigDecimal share = discount.multiply(item.amount())
                .divide(total, 2, RoundingMode.DOWN);
        result.add(new DiscountAllocation(item.sku(), share));
        allocated = allocated.add(share);
    }

    // 最后一项 = 总折扣 - 已分摊
    OrderItem last = items.get(items.size() - 1);
    result.add(new DiscountAllocation(last.sku(), discount.subtract(allocated)));

    // 断言
    BigDecimal check = result.stream()
            .map(DiscountAllocation::discount)
            .reduce(BigDecimal.ZERO, BigDecimal::add);
    if (check.compareTo(discount) != 0) {
        throw new IllegalStateException("分摊失败：" + check + " != " + discount);
    }

    return result;
}
```

**验证**：

```java
List<OrderItem> items = List.of(
    new OrderItem("A", new BigDecimal("50.00")),
    new OrderItem("B", new BigDecimal("30.00")),
    new OrderItem("C", new BigDecimal("20.00"))
);

allocate(new BigDecimal("10.00"), items);
// A: 10 × 50/100 = 5.00
// B: 10 × 30/100 = 3.00
// C: 10 - 5.00 - 3.00 = 2.00
// 总和 = 10.00 ✅
```

**更复杂的例子（有余数）**：

```java
List<OrderItem> items = List.of(
    new OrderItem("A", new BigDecimal("33.33")),
    new OrderItem("B", new BigDecimal("33.33")),
    new OrderItem("C", new BigDecimal("33.34"))
);

allocate(new BigDecimal("10.00"), items);
// 总 = 100.00
// A: 10 × 33.33/100 = 3.333 → 3.33（DOWN）
// B: 10 × 33.33/100 = 3.333 → 3.33
// C: 10 - 3.33 - 3.33 = 3.34
// 总和 = 10.00 ✅
```

**关键点**：

1. **用 `RoundingMode.DOWN`**：保证前 n-1 项不会分超
2. **最后一项补差**：`总折扣 - 已分摊`
3. **断言校验**：防止逻辑错误

**如果最后一项算出负数怎么办**？

```java
// 极端情况：discount 很小，前 n-1 项都是 0，最后一项 = discount（正常）
// 或者：discount > total（折扣大于订单金额）→ 业务上应该拒绝
if (discount.compareTo(total) > 0) {
    throw new IllegalArgumentException("折扣不能大于订单总额");
}
```

**如果要求「每项折扣不超过该项金额」**：

```java
BigDecimal share = discount.multiply(item.amount())
        .divide(total, 2, RoundingMode.DOWN);
share = share.min(item.amount());       // 不超过该项金额
```

**但这样可能导致总和不足**，需要更复杂的算法（最大余数法）：

```java
/**
 * 最大余数法：按比例计算，余数分配给小数部分最大的项。
 */
public static List<BigDecimal> allocateByLargestRemainder(
        BigDecimal total, List<BigDecimal> weights) {

    BigDecimal weightSum = weights.stream()
            .reduce(BigDecimal.ZERO, BigDecimal::add);

    // ① 计算精确份额和整数部分
    List<BigDecimal> exact = new ArrayList<>();
    List<BigDecimal> floors = new ArrayList<>();
    BigDecimal floorSum = BigDecimal.ZERO;

    for (BigDecimal w : weights) {
        BigDecimal share = total.multiply(w).divide(weightSum, 10, RoundingMode.HALF_UP);
        exact.add(share);
        BigDecimal floor = share.setScale(2, RoundingMode.DOWN);
        floors.add(floor);
        floorSum = floorSum.add(floor);
    }

    // ② 计算需要补的分数（单位：0.01）
    int centsToDistribute = total.subtract(floorSum)
            .movePointRight(2).intValueExact();

    // ③ 按余数从大到小排序，依次 +0.01
    List<Integer> order = new ArrayList<>();
    for (int i = 0; i < weights.size(); i++) order.add(i);
    order.sort((i, j) -> {
        BigDecimal ri = exact.get(i).subtract(floors.get(i));
        BigDecimal rj = exact.get(j).subtract(floors.get(j));
        return rj.compareTo(ri);        // 余数大的在前
    });

    List<BigDecimal> result = new ArrayList<>(floors);
    for (int k = 0; k < centsToDistribute; k++) {
        int idx = order.get(k % order.size());
        result.set(idx, result.get(idx).add(new BigDecimal("0.01")));
    }

    return result;
}
```

**这是「会计分摊」的标准算法**，保证：

- 总和精确
- 每项与理论值误差 ≤ 0.01
- 分配「公平」（余数大的优先）

**验证**：

```java
allocateByLargestRemainder(
    new BigDecimal("10.00"),
    List.of(new BigDecimal("1"), new BigDecimal("1"), new BigDecimal("1"))
);
// 理论值：3.3333... 每项
// floor：3.33 每项，sum = 9.99
// 需补 1 分 → 给余数最大的（都一样，取第一个）
// 结果：[3.34, 3.33, 3.33]
// sum = 10.00 ✅
```

**生产实践**：

**① 分摊结果必须落库**

```java
@Entity
public class OrderDiscountAllocation {
    private Long orderId;
    private String sku;
    private BigDecimal discountAmount;      // 分摊到该商品的折扣
}
```

**② 退款时按分摊金额退**

```java
// 用户退 A 商品 → 退 A 的金额 - A 分摊的折扣
BigDecimal refund = item.amount().subtract(allocation.discount());
```

**这要求分摊结果可重现**（不能每次算都不同）。

**③ 分摊算法要写单元测试**

```java
@Test
void allocationShouldSumToDiscount() {
    List<OrderItem> items = List.of(
        new OrderItem("A", new BigDecimal("33.33")),
        new OrderItem("B", new BigDecimal("33.33")),
        new OrderItem("C", new BigDecimal("33.34"))
    );

    for (int cents = 1; cents <= 10000; cents++) {      // 0.01 ~ 100.00
        BigDecimal discount = BigDecimal.valueOf(cents, 2);
        List<DiscountAllocation> result = allocate(discount, items);

        BigDecimal sum = result.stream()
                .map(DiscountAllocation::discount)
                .reduce(BigDecimal.ZERO, BigDecimal::add);

        assertThat(sum).isEqualByComparingTo(discount);
    }
}
```

**这是「穷举测试」**——把 0.01 到 100.00 全试一遍，确保没有边界问题。

**④ 用 `assertThat(...).isEqualByComparingTo(...)`**

```java
// ❌ 用 isEqualTo（会因 scale 失败）
assertThat(actual).isEqualTo(expected);

// ✅ 用 isEqualByComparingTo（只比数值）
assertThat(actual).isEqualByComparingTo(expected);
```

**AssertJ 的 `isEqualByComparingTo` 内部用 `compareTo`**，与业务语义一致。

</details>

**Q7：线上出现「对账差 0.01 元」，怎么排查？**

<details>
<summary>参考答案</summary>

**「差 0.01」是金额系统最常见的 bug，根源通常是「舍入」或「精度」**。

**排查清单（按概率排序）**：

**① 是否有 `double` 参与计算**

```java
// 搜索代码
grep -rn "double\|float\|Double\|Float" src/main/java --include="*.java" | grep -i "amount\|price\|money\|fee\|rate"
```

**典型错误**：

```java
double total = 0;
for (Order o : orders) total += o.getAmount();      // ❌
BigDecimal total = BigDecimal.valueOf(total);       // 误差已经产生
```

**② 舍入模式不一致**

```java
// 有的地方 HALF_UP，有的地方 HALF_EVEN
// 有的地方 DOWN
```

**搜索**：

```bash
grep -rn "RoundingMode\." src/main/java | grep -v "test"
```

**检查**：是否有超过 1 种模式？是否有 `setScale(x)` 不带模式？

**③ 舍入时机不一致**

```java
// A 服务：先乘税率再舍入
BigDecimal tax = price.multiply(rate).setScale(2, HALF_UP);

// B 服务：先舍入价格再乘税率
BigDecimal tax = price.setScale(2, HALF_UP).multiply(rate).setScale(2, HALF_UP);
```

**两边结果可能差 0.01**。

**④ 中间结果精度不足**

```java
// ❌ 日利率舍入到 2 位 → 0.00
BigDecimal dailyRate = annualRate.divide(BigDecimal.valueOf(365), 2, HALF_UP);

// ✅ 保留 10 位
BigDecimal dailyRate = annualRate.divide(BigDecimal.valueOf(365), 10, HALF_UP);
```

**⑤ 数据库精度截断**

```sql
-- DECIMAL(10,2)：插入 1.005 会被舍入
INSERT INTO t (amount) VALUES (1.005);
-- MySQL 5.7 默认四舍五入 → 1.01
-- 但某些配置下会截断 → 1.00
```

**检查**：

```sql
SHOW VARIABLES LIKE 'sql_mode';
-- 检查是否有 STRICT_TRANS_TABLES
```

**⑥ 分摊算法丢分**

```java
// ❌ 简单除法
BigDecimal per = total.divide(BigDecimal.valueOf(3), 2, HALF_UP);
// 33.33 × 3 = 99.99，少 0.01
```

**⑦ 多次舍入累积**

```java
// ❌ 每一步都舍入
BigDecimal a = x.setScale(2, HALF_UP);
BigDecimal b = a.multiply(y).setScale(2, HALF_UP);
BigDecimal c = b.add(z).setScale(2, HALF_UP);

// ✅ 中间保持精度
BigDecimal c = x.multiply(y).add(z).setScale(2, HALF_UP);
```

**⑧ 并发导致重复计算**

```java
// 两个线程同时给同一个订单加金额
// 用 BigDecimal 但没加锁 → 丢失更新
```

**⑨ 序列化丢精度**

```java
// JSON 数字 → 前端 double → 后端 BigDecimal
// 19.99 → 19.989999999999998
```

**修**：金额用字符串传输。

**⑩ 时区/日期导致的重复计算**

```java
// 跨天计算时，日期边界不同 → 同一笔被算两次或漏算
```

**排查工具**：

**① 逐笔比对**

```sql
-- 找出差异的订单
SELECT
    a.order_id,
    a.amount AS our_amount,
    b.amount AS their_amount,
    a.amount - b.amount AS diff
FROM our_orders a
JOIN their_orders b ON a.order_id = b.order_id
WHERE a.amount != b.amount
ORDER BY ABS(a.amount - b.amount) DESC;
```

**② 复现计算**

```java
// 用日志记录每一步的中间值（不截断）
log.info("price={}, qty={}, rate={}, subtotal={}, tax={}, total={}",
    price.toPlainString(), qty, rate.toPlainString(),
    subtotal.toPlainString(), tax.toPlainString(), total.toPlainString());
```

**关键**：**用 `toPlainString()`**，不要用 `toString()`（可能科学计数法）。

**③ 单元测试穷举**

```java
@Test
void totalShouldBeExact() {
    for (int cents = 1; cents <= 100000; cents++) {
        BigDecimal price = BigDecimal.valueOf(cents, 2);
        // ... 计算
        assertThat(computed).isEqualByComparingTo(expected);
    }
}
```

**④ 用 `BigDecimal` 的 `compareTo` 而不是 `equals` 做断言**

```java
// ❌ 会因 scale 失败
assertThat(actual).isEqualTo(new BigDecimal("10.0"));

// ✅
assertThat(actual).isEqualByComparingTo(new BigDecimal("10.00"));
```

**预防措施**：

| 措施 | 说明 |
|---|---|
| **禁用 `double` 处理金额** | 用 ArchUnit / SonarQube 规则检查 |
| **统一 `RoundingMode` 常量** | `MoneyConstants.HALF_UP` |
| **统一 `scale`** | 构造 `Money` 时 `setScale` |
| **中间计算不舍入** | 只在落账时舍入 |
| **分摊必断言** | `sum == total` |
| **金额用字符串传输** | JSON 里 `"19.99"` 而不是 `19.99` |
| **穷举测试** | 0.01 ~ 100.00 全试 |
| **对账任务** | 每日自动比对 |

**ArchUnit 规则（防止 `double` 混入）**：

```java
@ArchTest
static final ArchRule noDoubleForMoney =
    noFields()
        .that().haveNameMatching(".*(amount|price|fee|money|rate).*")
        .should().haveRawType(double.class)
        .orShould().haveRawType(Double.class)
        .because("金额字段不能用 double");
```

**SonarQube 规则**：`java:S2111`（"Use a "BigDecimal" to represent a monetary value"）。

**最终建议**：

> **「差 0.01」不是「差不多」，是 bug。**
> **金额系统必须做到「分毫不差」，这需要在设计阶段就统一规则，而不是事后排查。**

</details>

---

## 8. 延伸阅读

| 想深入 | 看什么 |
|---|---|
| 二进制与浮点 | 第 1 卷第 2 章「零基础必读」 |
| `equals` 与 `compareTo` | 本卷第 5 章 2.5 |
| 不可变对象 | 本卷第 8 章 |
| IEEE 754 标准 | IEEE 754-2019 |
| 《Effective Java》第 60 条 | 需要精确答案时避免 float 和 double |
| 中国《企业会计准则》 | 金额舍入规则 |

---

**下一章** → [第 11 章 · 异常体系与业务异常设计](11-异常体系与业务异常设计.md)