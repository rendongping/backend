# 第 9 章 · 日期时间 API

> **一句话结论**：`java.time`（JSR-310，JDK 8）用**「不可变 + 明确时区 + 明确日历系统」**重写了日期时间。
> 核心是**四个概念**：`Instant`（时间戳）、`LocalDate/LocalTime/LocalDateTime`（无时区的日期时间）、
> `ZonedDateTime`（带时区）、`Duration/Period`（时长与期间）。
> **`Date` / `Calendar` / `SimpleDateFormat` 一律不用**——它们是可变的、线程不安全的、月份从 0 开始的。

---

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 为什么不可变对象线程安全？ | 第 6 章 2.1 |
| 2. `equals` 与 `compareTo` 的区别？ | 第 5 章 2.5 |
| 3. 时区是什么？ | 本章 2.1 |

---

## 1. 它解决什么问题

### 1.1 `Date` 的七宗罪

```java
// ① 月份从 0 开始（1 月 = 0）
Date d = new Date(2024 - 1900, 0, 15);      // 2024 年 1 月 15 日？？
// 年份还要减 1900！

// ② 可变
Date d1 = new Date();
Date d2 = d1;
d1.setTime(0);          // d2 也变了！

// ③ 线程不安全
SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd");
// 多线程共用 → 解析结果错乱、抛异常

// ④ 时区隐式
new Date().toString();  // "Mon Jan 15 10:30:00 CST 2024"
// CST 是哪个时区？中国标准时间还是美国中部时间？

// ⑤ 没有「只有日期」的概念
// 要用 Date 表示「2024-01-15」，只能把时分秒设为 0，但时区一变就错了

// ⑥ 计算能力弱
// 加 30 天？自己算毫秒

// ⑦ 与 SQL 类型混淆
java.util.Date vs java.sql.Date vs java.sql.Timestamp
```

### 1.2 `java.time` 的设计

| 问题 | `java.time` 的解法 |
|---|---|
| 月份从 0 开始 | `Month.JANUARY`（1~12） |
| 可变 | **全部不可变**（`plus`/`minus` 返回新对象） |
| 线程不安全 | **不可变 → 天然线程安全** |
| 时区隐式 | **类型上区分**：`LocalDate`（无时区）/ `ZonedDateTime`（有时区） |
| 没有「纯日期」 | `LocalDate` / `LocalTime` / `LocalDateTime` |
| 计算能力弱 | `plusDays` / `minus` / `TemporalAdjusters` |
| SQL 类型混淆 | JDBC 4.2 起直接支持 `java.time` |

### 1.3 核心类型全景

```
                    ┌─────────────────────────────────────────┐
                    │  java.time 的核心类型                    │
                    └─────────────────────────────────────────┘

【时间点】
  Instant                    时间戳（UTC，纳秒精度）
  Clock                      时钟（可替换，测试用）

【无时区的日期时间】
  LocalDate                  年-月-日         2024-01-15
  LocalTime                  时:分:秒.纳秒     10:30:00
  LocalDateTime              年-月-日 时:分:秒 2024-01-15T10:30

【带时区的日期时间】
  ZonedDateTime              2024-01-15T10:30+08:00[Asia/Shanghai]
  OffsetDateTime             2024-01-15T10:30+08:00
  OffsetTime                 10:30+08:00

【时区/偏移量】
  ZoneId                     Asia/Shanghai（含夏令时规则）
  ZoneOffset                 +08:00（固定偏移）

【时长】
  Duration                   时间量（秒 + 纳秒）  3 小时
  Period                     日期量（年 + 月 + 日） 3 个月

【格式化】
  DateTimeFormatter          不可变、线程安全
  FormatStyle / TextStyle    预定义风格

【其他】
  Year / YearMonth / MonthDay
  DayOfWeek / Month
  TemporalAdjusters          常用调整器（下个周一、月末…）
```

---

## 2. 核心原理

### 2.1 时间的三层模型

**理解 `java.time` 的关键：分清「时间点」与「墙上时间」**。

| 概念 | 含义 | 类型 |
|---|---|---|
| **时间点（Instant）** | 宇宙中的某一刻，全球唯一 | `Instant` |
| **墙上时间（Local*）** | 日历上显示的时间，**没有时区就没有意义** | `LocalDate` / `LocalDateTime` |
| **带时区的时间** | 墙上时间 + 时区偏移 | `ZonedDateTime` |

**举例**：

```
时间点：2024-01-15T02:30:00Z（UTC）
  ↓ 在 Asia/Shanghai（UTC+8）
墙上时间：2024-01-15T10:30
  ↓ 在 America/New_York（UTC-5）
墙上时间：2024-01-14T21:30
```

**同一个时间点，不同时区的墙上时间完全不同**。

**这就是为什么**：

- **数据库存时间用 `Instant`（或 `timestamp`）**
- **展示给用户用 `ZonedDateTime`（或按用户时区转换）**
- **`LocalDateTime` 只适合「本地业务时间」（如「每天 9 点开门」）**

**常见错误**：

```java
// ❌ 用 LocalDateTime 表示「订单创建时间」
LocalDateTime createdAt = LocalDateTime.now();
// 服务器在 UTC+8，用户在美国看到的是「北京时间」
// 而且没有时区信息，无法正确转换

// ✅ 用 Instant
Instant createdAt = Instant.now();
// 或 ZonedDateTime（如果需要保留原始时区）
```

### 2.2 `Instant`：时间戳

```java
Instant now = Instant.now();                 // 2024-01-15T02:30:00.123456Z
Instant epoch = Instant.EPOCH;               // 1970-01-01T00:00:00Z
Instant fromMillis = Instant.ofEpochMilli(1705285800000L);
Instant fromSeconds = Instant.ofEpochSecond(1705285800L, 123456789L);   // 秒 + 纳秒
```

**内部结构**：

```java
public final class Instant implements Temporal, TemporalAdjuster, Comparable<Instant>, Serializable {
    private final long seconds;      // 从 1970-01-01T00:00:00Z 起的秒数
    private final int nanos;         // 0 ~ 999,999,999
}
```

**注意**：**`Instant` 的精度是纳秒**，但**`System.currentTimeMillis()` 只有毫秒**。

```java
Instant.now();      // 在 JDK 9+ 用 Clock.systemUTC()，精度取决于系统
// Linux 上可能是微秒，Windows 上通常毫秒
```

**`Instant` 的常用操作**：

```java
Instant now = Instant.now();

now.plusSeconds(60);
now.plusMillis(500);
now.plusNanos(1000);
now.minus(Duration.ofHours(1));

now.isBefore(other);
now.isAfter(other);

now.toEpochMilli();          // 毫秒时间戳
now.getEpochSecond();        // 秒时间戳
```

**`Instant` 没有「年月日」**：

```java
now.getYear();       // ❌ 编译错误
// 因为「年」依赖于时区
```

**要取年月日，必须先指定时区**：

```java
ZonedDateTime zdt = now.atZone(ZoneId.of("Asia/Shanghai"));
zdt.getYear();       // ✅
```

### 2.3 `LocalDate` / `LocalTime` / `LocalDateTime`

```java
// LocalDate：只有日期
LocalDate date = LocalDate.of(2024, 1, 15);
LocalDate today = LocalDate.now();
LocalDate parsed = LocalDate.parse("2024-01-15");      // ISO 格式

date.getYear();          // 2024
date.getMonth();         // JANUARY（枚举）
date.getMonthValue();    // 1（1~12，不是 0~11！）
date.getDayOfMonth();    // 15
date.getDayOfWeek();     // MONDAY
date.getDayOfYear();     // 15
date.lengthOfMonth();    // 31
date.isLeapYear();       // true

// LocalTime：只有时间
LocalTime time = LocalTime.of(10, 30, 15, 123456789);
time.getHour();          // 10
time.getMinute();        // 30
time.getSecond();        // 15
time.getNano();          // 123456789

// LocalDateTime：日期 + 时间
LocalDateTime dt = LocalDateTime.of(2024, 1, 15, 10, 30);
LocalDateTime dt2 = LocalDateTime.of(date, time);
LocalDateTime dt3 = date.atTime(10, 30);
LocalDateTime dt4 = time.atDate(date);
```

**`LocalDateTime` 的内部结构**：

```java
public final class LocalDateTime {
    private final LocalDate date;
    private final LocalTime time;
}
```

**`LocalDateTime` 没有时区**：

```java
LocalDateTime dt = LocalDateTime.of(2024, 1, 15, 10, 30);
dt.toInstant(ZoneOffset.UTC);              // 需要显式给偏移
dt.atZone(ZoneId.of("Asia/Shanghai"));     // 需要显式给时区
```

**`LocalDate` 的边界值**：

```java
LocalDate.MIN;      // -999999999-01-01
LocalDate.MAX;      // +999999999-12-31
```

**注意**：`LocalDate` 支持负年份（公元前）。

### 2.4 `ZonedDateTime` / `OffsetDateTime`

```java
// ZonedDateTime：带时区（含夏令时规则）
ZonedDateTime zdt = ZonedDateTime.now();                              // 系统默认时区
ZonedDateTime shanghai = ZonedDateTime.now(ZoneId.of("Asia/Shanghai"));
ZonedDateTime fromInstant = Instant.now().atZone(ZoneId.of("Asia/Shanghai"));

zdt.getZone();              // Asia/Shanghai
zdt.getOffset();            // +08:00
zdt.toInstant();            // 转回时间点
zdt.toLocalDateTime();      // 丢掉时区（危险！）

// OffsetDateTime：只有偏移量（不含时区规则）
OffsetDateTime odt = OffsetDateTime.now();
OffsetDateTime utc = OffsetDateTime.now(ZoneOffset.UTC);
```

**`ZonedDateTime` vs `OffsetDateTime`**：

| | `ZonedDateTime` | `OffsetDateTime` |
|---|---|---|
| 包含 | 时区 ID + 偏移 | 只有偏移 |
| 夏令时 | ✅ 自动处理 | ❌ 不处理 |
| 大小 | 大（含 `ZoneRules`） | 小 |
| 适用 | 用户本地时间 | 数据库、日志、协议 |

**举例说明差异**：

```java
// 美国东部时间 2024-03-10 02:30 不存在（夏令时跳过）
ZonedDateTime.of(2024, 3, 10, 2, 30, 0, 0, ZoneId.of("America/New_York"));
// → 自动调整为 2024-03-10T03:30-04:00[America/New_York]

// OffsetDateTime 不处理这种规则
OffsetDateTime.of(2024, 3, 10, 2, 30, 0, 0, ZoneOffset.ofHours(-5));
// → 保留 02:30（即使这个时刻在当地不存在）
```

**选择建议**：

- **需要「用户本地时间」**（如「明天上午 9 点提醒」）→ `ZonedDateTime`
- **存储/传输**（数据库、JSON、日志）→ `Instant` 或 `OffsetDateTime`

### 2.5 `Duration` vs `Period`

| | `Duration` | `Period` |
|---|---|---|
| 单位 | 秒 + 纳秒 | 年 + 月 + 日 |
| 用于 | `Instant` / `LocalTime` / `LocalDateTime` | `LocalDate` |
| 例子 | 3 小时 20 分 | 2 年 3 个月 5 天 |
| 可否用于日期 | ⚠️ 可以但按 24 小时算 | ✅ |
| 可否用于时间 | ✅ | ❌ |

```java
// Duration：时间量
Duration d = Duration.ofHours(3).plusMinutes(20);
Duration.between(start, end);              // 两个 Instant/LocalDateTime 之间
d.toMinutes();                             // 200
d.toSeconds();                             // 12000
d.toMillis();                              // 12000000

// Period：日期量
Period p = Period.of(2, 3, 5);             // 2 年 3 月 5 天
Period.between(date1, date2);
p.getYears();                              // 2
p.getMonths();                             // 3
p.getDays();                               // 5
```

**关键差异：跨夏令时**

```java
LocalDate d1 = LocalDate.of(2024, 3, 9);
LocalDate d2 = LocalDate.of(2024, 3, 11);

// Period：2 天
Period.between(d1, d2).getDays();          // 2

// Duration（按 24 小时算）：
Duration.between(d1.atStartOfDay(), d2.atStartOfDay());   // PT48H
// 但如果用 ZonedDateTime（跨夏令时）
ZonedDateTime z1 = d1.atStartOfDay(ZoneId.of("America/New_York"));
ZonedDateTime z2 = d2.atStartOfDay(ZoneId.of("America/New_York"));
Duration.between(z1, z2);                  // PT47H！（少 1 小时）
```

**规则**：

- **「日历上的差」用 `Period` / `ChronoUnit.DAYS`**
- **「实际经过的时间」用 `Duration`**

**`ChronoUnit` 的便捷方法**：

```java
ChronoUnit.DAYS.between(d1, d2);           // 2（日历天）
ChronoUnit.HOURS.between(t1, t2);          // 实际小时
ChronoUnit.MONTHS.between(d1, d2);         // 月数
ChronoUnit.YEARS.between(d1, d2);          // 年数
```

### 2.6 `DateTimeFormatter`

**三种创建方式**：

```java
// ① 预定义常量（推荐）
DateTimeFormatter.ISO_LOCAL_DATE;          // 2024-01-15
DateTimeFormatter.ISO_LOCAL_DATE_TIME;     // 2024-01-15T10:30:00
DateTimeFormatter.ISO_INSTANT;             // 2024-01-15T02:30:00Z
DateTimeFormatter.ISO_ZONED_DATE_TIME;     // 2024-01-15T10:30+08:00[Asia/Shanghai]

// ② 自定义 pattern
DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

// ③ 本地化风格
DateTimeFormatter.ofLocalizedDate(FormatStyle.LONG)
    .withLocale(Locale.CHINA);             // 2024年1月15日
```

**格式化与解析**：

```java
DateTimeFormatter fmt = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

// 格式化
String s = LocalDateTime.now().format(fmt);           // "2024-01-15 10:30:00"
String s2 = fmt.format(LocalDateTime.now());          // 等价

// 解析
LocalDateTime dt = LocalDateTime.parse("2024-01-15 10:30:00", fmt);
```

**⚠️ `DateTimeFormatter` 是线程安全的**（不可变）：

```java
// ✅ 可以定义为静态常量
public static final DateTimeFormatter FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd");

// ✅ 多线程共用安全
```

**这与 `SimpleDateFormat` 形成鲜明对比**（后者必须每次 new 或 ThreadLocal）。

**pattern 字母表**（易错点）：

| 字母 | 含义 | 示例 |
|---|---|---|
| `y` | 年（year） | `2024` |
| `u` | 年（proleptic year） | `2024` |
| `M` | 月 | `01` |
| `d` | 日 | `15` |
| `H` | 时（0-23） | `10` |
| `h` | 时（1-12） | `10` |
| `m` | 分 | `30` |
| `s` | 秒 | `45` |
| `S` | 毫秒/纳秒（小数秒） | `123` |
| `E` | 星期 | `Mon` / `星期一` |
| `a` | 上午/下午 | `AM` |
| `z` | 时区名 | `CST` |
| `Z` | 偏移 | `+0800` |
| `X` | 偏移（ISO） | `+08` |
| `n` | 纳秒 | `123456789` |
| `D` | 一年中的第几天 | `15` |
| `w` | 一年中的第几周 | `3` |
| `G` | 纪元 | `AD` |
| `'` | 转义 | `'T'` → 字面量 T |

**易错点**：

| 写法 | 问题 |
|---|---|
| `YYYY` | ❌ **周历年**（week-based year），跨年周会错 |
| `yyyy` | ✅ 日历年 |
| `DD` | ❌ 一年中的第几天 |
| `dd` | ✅ 月中的第几天 |
| `mm` | ❌ 分钟 |
| `MM` | ✅ 月份 |
| `hh` | ⚠️ 12 小时制（需配 `a`） |
| `HH` | ✅ 24 小时制 |

**`YYYY` 的经典 bug**：

```java
DateTimeFormatter wrong = DateTimeFormatter.ofPattern("YYYY-MM-dd");
DateTimeFormatter right = DateTimeFormatter.ofPattern("yyyy-MM-dd");

LocalDate d = LocalDate.of(2024, 12, 30);    // 周一
d.format(wrong);    // "2025-12-30"  ← 年份错了！
d.format(right);    // "2024-12-30"  ✅
```

**原因**：2024-12-30 属于 **2025 年的第 1 周**（ISO 周历规则：包含 1 月 4 日的那周是第 1 周）。`YYYY` 取周历年，所以是 2025。

**这是生产事故的高发点**。

### 2.7 `TemporalAdjusters`

```java
LocalDate today = LocalDate.of(2024, 1, 15);    // 周一

today.with(TemporalAdjusters.next(DayOfWeek.MONDAY));         // 2024-01-22
today.with(TemporalAdjusters.nextOrSame(DayOfWeek.MONDAY));   // 2024-01-15
today.with(TemporalAdjusters.previous(DayOfWeek.FRIDAY));     // 2024-01-12
today.with(TemporalAdjusters.firstDayOfMonth());              // 2024-01-01
today.with(TemporalAdjusters.lastDayOfMonth());               // 2024-01-31
today.with(TemporalAdjusters.firstDayOfNextMonth());          // 2024-02-01
today.with(TemporalAdjusters.firstInMonth(DayOfWeek.MONDAY)); // 2024-01-01
today.with(TemporalAdjusters.lastInMonth(DayOfWeek.FRIDAY));  // 2024-01-26
today.with(TemporalAdjusters.dayOfWeekInMonth(2, DayOfWeek.MONDAY)); // 第二个周一 → 2024-01-08
```

**自定义调整器**：

```java
// 下个工作日
TemporalAdjuster nextWorkday = t -> {
    LocalDate d = LocalDate.from(t).plusDays(1);
    while (d.getDayOfWeek() == DayOfWeek.SATURDAY || d.getDayOfWeek() == DayOfWeek.SUNDAY) {
        d = d.plusDays(1);
    }
    return d;
};

today.with(nextWorkday);      // 2024-01-16（周二）
```

### 2.8 时区 `ZoneId`

```java
ZoneId.systemDefault();                        // 系统时区
ZoneId.of("Asia/Shanghai");                    // 按 ID
ZoneId.of("+08:00");                           // 按偏移
ZoneId.getAvailableZoneIds();                  // 所有可用 ID（约 600 个）
ZoneOffset.UTC;                                // UTC
```

**⚠️ 不要用三字母缩写**：

```java
ZoneId.of("CST");      // 💥 ZoneRulesException
// CST 有歧义：China Standard Time / Central Standard Time / Cuba Standard Time
```

**必须用 `Region/City` 格式**：

```java
ZoneId.of("Asia/Shanghai");        // ✅
ZoneId.of("America/Chicago");      // ✅
```

**时区数据来源**：JDK 内置 **IANA tzdata**，需要随 JDK 更新（夏令时规则会变）。

**JDK 的 tzdata 版本**：

```java
// 查看当前 tzdata 版本
System.out.println(java.time.zone.ZoneRulesProvider.getVersions("Asia/Shanghai"));
```

**时区数据库过期的后果**：某国改了夏令时规则，但 JDK 没更新 → 时间计算错误。

**生产建议**：

- **服务器统一用 UTC**（`-Duser.timezone=UTC`）
- **只在展示层转换时区**
- **定期更新 JDK**（tzdata 随 JDK 更新）

---

## 3. 正确用法

### 3.1 类型选择决策树

```
要表示什么？
├─ 一个时间点（全球唯一）
│   ├─ 存数据库 / 日志 / 传输 → Instant
│   └─ 需要保留原始时区 → ZonedDateTime
├─ 日历上的日期（无时间）
│   └─ 生日、账期、节假日 → LocalDate
├─ 一天中的时间（无日期）
│   └─ 营业时间、闹钟 → LocalTime
├─ 日期 + 时间，但「本地业务时间」
│   └─ 「每天 9 点开门」→ LocalDateTime
├─ 时长
│   ├─ 精确时间量（秒/纳秒）→ Duration
│   └─ 日历量（年/月/日）→ Period
└─ 只要年 / 年月 / 月日
    └─ Year / YearMonth / MonthDay
```

**关键判断**：

| 问题 | 用 `Instant` | 用 `LocalDateTime` |
|---|---|---|
| 需要跨时区一致吗？ | ✅ | ❌ |
| 需要计算时间差（小时）吗？ | ✅ | ⚠️（假设无夏令时） |
| 是「事件发生时刻」吗？ | ✅ | ❌ |
| 是「本地约定时间」吗？ | ❌ | ✅ |

### 3.2 数据库映射

**JDBC 4.2（JDK 8+）直接支持 `java.time`**：

| SQL 类型 | Java 类型 | JDBC 方法 |
|---|---|---|
| `DATE` | `LocalDate` | `getObject(i, LocalDate.class)` |
| `TIME` | `LocalTime` | `getObject(i, LocalTime.class)` |
| `TIMESTAMP` | `LocalDateTime` | `getObject(i, LocalDateTime.class)` |
| `TIMESTAMP WITH TIME ZONE` | `OffsetDateTime` | `getObject(i, OffsetDateTime.class)` |

**MySQL 的坑**：

```sql
-- MySQL 的 TIMESTAMP 会自动转时区！
CREATE TABLE t (
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,     -- ⚠️ 受 time_zone 影响
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP       -- 不受影响
);
```

| MySQL 类型 | 存储 | 时区行为 |
|---|---|---|
| `DATETIME` | 字面值 | **不转时区**（存什么读什么） |
| `TIMESTAMP` | UTC 时间戳 | **读写时按会话时区转换** |

**推荐**：

```sql
-- ✅ 存时间点用 TIMESTAMP + 服务器统一 UTC
created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP

-- ✅ 存「本地业务时间」用 DATETIME
business_date DATETIME NOT NULL
```

**JPA / Hibernate 映射**：

```java
@Entity
public class Order {
    // ✅ 时间点
    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    // ✅ 本地日期
    @Column(nullable = false)
    private LocalDate businessDate;

    // ⚠️ 避免
    @Temporal(TemporalType.TIMESTAMP)
    private Date legacyDate;
}
```

**MyBatis 映射**：

```xml
<resultMap id="orderMap" type="Order">
    <result column="created_at" property="createdAt"
            javaType="java.time.Instant"/>
    <result column="business_date" property="businessDate"
            javaType="java.time.LocalDate"/>
</resultMap>
```

**MyBatis 3.4.5+ 原生支持 `java.time`**。

**JSON 序列化**：

```java
public record OrderDto(
        Instant createdAt,
        LocalDate businessDate
) { }
```

**Jackson（需 `jackson-datatype-jsr310`）**：

```java
ObjectMapper mapper = new ObjectMapper()
    .registerModule(new JavaTimeModule())
    .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);   // 输出 ISO 字符串

// {"createdAt":"2024-01-15T02:30:00Z","businessDate":"2024-01-15"}
```

**Spring Boot 自动配置**：

```yaml
spring:
  jackson:
    serialization:
      write-dates-as-timestamps: false    # 输出 ISO 格式
    date-format: yyyy-MM-dd HH:mm:ss      # ⚠️ 只影响 java.util.Date
```

**注意**：`spring.jackson.date-format` **不影响 `java.time`**。要自定义 `java.time` 格式，用 `@JsonFormat` 或全局配置。

```java
public record OrderDto(
        @JsonFormat(pattern = "yyyy-MM-dd HH:mm:ss", timezone = "Asia/Shanghai")
        LocalDateTime createdAt
) { }
```

### 3.3 常见的日期计算

```java
LocalDate today = LocalDate.now();

// 加减
today.plusDays(30);
today.plusWeeks(2);
today.plusMonths(3);
today.plusYears(1);
today.minusDays(7);

// 月末、月初
today.with(TemporalAdjusters.lastDayOfMonth());
today.with(TemporalAdjusters.firstDayOfMonth());

// 下个周一
today.with(TemporalAdjusters.next(DayOfWeek.MONDAY));

// 判断
today.isBefore(other);
today.isAfter(other);
today.isEqual(other);
today.isLeapYear();
today.isWeekend();          // ❌ 没有这个方法，自己写

// 周末判断
boolean isWeekend = today.getDayOfWeek() == DayOfWeek.SATURDAY
                 || today.getDayOfWeek() == DayOfWeek.SUNDAY;

// 年龄计算
Period age = Period.between(birthday, today);
int years = age.getYears();

// 天数差
long days = ChronoUnit.DAYS.between(start, end);

// 是否同一天
date1.isEqual(date2);       // ✅（不要用 equals，见坑 5）
```

**「一个月后」的月末问题**：

```java
LocalDate jan31 = LocalDate.of(2024, 1, 31);
jan31.plusMonths(1);        // 2024-02-29（自动调整到月末）
jan31.plusMonths(2);        // 2024-03-31
```

**`plusMonths` 会「尽量保持日」**，超出则取月末。这与 `Calendar` 的行为一致。

### 3.4 时间区间

**`java.time` 没有内置的「区间」类型**（除了 `Period` / `Duration`）。

**自己定义**：

```java
public record DateRange(LocalDate start, LocalDate end) {
    public DateRange {
        Objects.requireNonNull(start);
        Objects.requireNonNull(end);
        if (start.isAfter(end)) {
            throw new IllegalArgumentException("start 不能晚于 end");
        }
    }

    public boolean contains(LocalDate date) {
        return !date.isBefore(start) && !date.isAfter(end);
    }

    public boolean overlaps(DateRange other) {
        return !this.end.isBefore(other.start) && !other.end.isBefore(this.start);
    }

    public long days() {
        return ChronoUnit.DAYS.between(start, end) + 1;      // 含首尾
    }

    public Stream<LocalDate> stream() {
        return start.datesUntil(end.plusDays(1));
    }
}
```

**`datesUntil`（JDK 9+）**：

```java
LocalDate.of(2024, 1, 1).datesUntil(LocalDate.of(2024, 1, 5))
    .forEach(System.out::println);
// 2024-01-01
// 2024-01-02
// 2024-01-03
// 2024-01-04（不含 end）
```

### 3.5 测试中的时间

**问题**：`LocalDate.now()` / `Instant.now()` 依赖系统时钟，测试不可重复。

**方案 1：`Clock` 注入（推荐）**

```java
@Service
public class OrderService {
    private final Clock clock;

    public OrderService(Clock clock) { this.clock = clock; }

    public Order create() {
        return new Order(Instant.now(clock));      // 用注入的 clock
    }
}

// 生产配置
@Bean
Clock clock() { return Clock.systemUTC(); }

// 测试
Clock fixed = Clock.fixed(Instant.parse("2024-01-15T02:30:00Z"), ZoneOffset.UTC);
OrderService service = new OrderService(fixed);
```

**方案 2：`Clock.offset`（模拟时间流逝）**

```java
Clock base = Clock.fixed(Instant.parse("2024-01-15T02:30:00Z"), ZoneOffset.UTC);
Clock later = Clock.offset(base, Duration.ofHours(3));
Instant.now(later);      // 2024-01-15T05:30:00Z
```

**方案 3：Mockito mock 静态方法（不推荐）**

```java
try (MockedStatic<LocalDate> mocked = mockStatic(LocalDate.class)) {
    mocked.when(LocalDate::now).thenReturn(LocalDate.of(2024, 1, 15));
    // ...
}
```

**缺点**：`mockStatic` 有性能开销，且破坏并行测试。

**推荐**：**`Clock` 注入**。这是 `java.time` 设计时就考虑到的（`now(Clock)` 重载）。

### 3.6 与旧 API 的互操作

```java
// java.util.Date → Instant
Date legacy = new Date();
Instant instant = legacy.toInstant();

// Instant → Date
Date back = Date.from(instant);

// Calendar → ZonedDateTime
Calendar cal = Calendar.getInstance();
ZonedDateTime zdt = ZonedDateTime.ofInstant(cal.toInstant(), cal.getZone());

// LocalDateTime → Date（需要时区）
Date d = Date.from(ldt.atZone(ZoneId.systemDefault()).toInstant());

// java.sql.Timestamp → LocalDateTime
Timestamp ts = Timestamp.valueOf("2024-01-15 10:30:00");
LocalDateTime ldt = ts.toLocalDateTime();

// LocalDate → java.sql.Date
java.sql.Date sqlDate = java.sql.Date.valueOf(localDate);
```

**`java.sql.Date` 的坑**：

```java
java.sql.Date sqlDate = java.sql.Date.valueOf("2024-01-15");
sqlDate.toLocalDate();      // ✅ 2024-01-15

// 但 sqlDate 继承了 java.util.Date，有 setTime 方法
sqlDate.setTime(0);         // ⚠️ 可以改（虽然会抛 UnsupportedOperationException）
```

**`java.sql.Date` 的 `toInstant()` 会抛异常**：

```java
new java.sql.Date(System.currentTimeMillis()).toInstant();
// 💥 UnsupportedOperationException
// 因为 sql.Date 没有时间部分，无法确定时间点
```

**规则**：**新代码一律用 `java.time`，只在边界（JDBC 驱动、老 API）转换**。

---

## 4. 版本对照

| 特性 | 版本 | 说明 |
|---|---|---|
| `java.util.Date` | 1.0 | 可变、月份从 0 |
| `Calendar` | 1.1 | 部分修复，仍可变 |
| `SimpleDateFormat` | 1.1 | **线程不安全** |
| `java.time`（JSR-310） | **JDK 8** | `LocalDate` / `Instant` / `Duration` |
| JDBC 4.2 支持 `java.time` | **JDK 8** | `getObject(i, LocalDate.class)` |
| `LocalDate.datesUntil` | **JDK 9** | 日期区间流 |
| `Instant.now()` 精度提升 | **JDK 9** | 微秒级（Linux） |
| `Duration.toDaysPart` 等 | **JDK 9** | 分段取值 |
| `DateTimeFormatter` 的 `ofPattern` 支持 `u` | **JDK 8** | |
| `Clock.tick` 精度 | JDK 8 | |

**JDK 8 之前的替代**：

```java
// ❌ 老代码
Calendar cal = Calendar.getInstance();
cal.add(Calendar.DAY_OF_MONTH, 30);
Date result = cal.getTime();

// ✅ JDK 8+
LocalDate.now().plusDays(30);
```

**Joda-Time**：`java.time` 的设计基础（由同一作者 Stephen Colebourne 主导）。**JDK 8+ 不需要 Joda-Time**。

---

## 5. 对比与选型

### 5.1 `java.time` vs `java.util.Date` / `Calendar`

| | `java.time` | `Date` / `Calendar` |
|---|---|---|
| 不可变 | ✅ | ❌ |
| 线程安全 | ✅ | ❌（`SimpleDateFormat`） |
| 月份 | 1~12 | 0~11 |
| 类型区分 | ✅（`LocalDate` / `Instant` / `Zoned`） | ❌（都是 `Date`） |
| 时区 | 显式 | 隐式 |
| API 可读性 | ✅（`plusDays`） | ❌（`add(Calendar.DAY_OF_MONTH, 30)`） |
| 推荐 | **全部新代码** | 仅遗留代码 |

### 5.2 `LocalDateTime` vs `Instant` vs `ZonedDateTime`

| | `LocalDateTime` | `Instant` | `ZonedDateTime` |
|---|---|---|---|
| 时区 | ❌ | UTC | ✅ |
| 可比较（跨时区） | ⚠️ 只在同一时区有意义 | ✅ | ✅ |
| 大小 | 小 | 最小（16 字节） | 大 |
| 数据库 | `DATETIME` | `TIMESTAMP` | `TIMESTAMP WITH TZ` |
| 适用 | 本地业务时间 | **事件时刻** | 用户本地时间 |

**决策**：

```java
// 事件发生时间 → Instant
order.setCreatedAt(Instant.now());

// 「每天 9 点提醒」→ LocalTime
LocalTime reminderTime = LocalTime.of(9, 0);

// 「2024 年 1 月的账期」→ YearMonth
YearMonth billingMonth = YearMonth.of(2024, 1);

// 「用户在纽约预约了明天 10 点」→ ZonedDateTime
ZonedDateTime appointment = ZonedDateTime.of(
    LocalDate.now().plusDays(1), LocalTime.of(10, 0), ZoneId.of("America/New_York"));
```

### 5.3 `Duration` vs `Period` vs `ChronoUnit`

| | `Duration` | `Period` | `ChronoUnit` |
|---|---|---|---|
| 返回 | 时长对象 | 期间对象 | `long` 数值 |
| 精度 | 纳秒 | 天 | 指定单位 |
| 适用 | 时间差 | 日期差 | 任意差值 |
| 例 | `Duration.between(t1, t2)` | `Period.between(d1, d2)` | `ChronoUnit.DAYS.between(d1, d2)` |

**选择**：

```java
// 只要数值 → ChronoUnit
long days = ChronoUnit.DAYS.between(start, end);

// 要「3 年 2 个月 5 天」→ Period
Period p = Period.between(birthday, today);

// 要「2 小时 30 分」→ Duration
Duration d = Duration.between(startTime, endTime);
```

### 5.4 格式化：`DateTimeFormatter` vs `SimpleDateFormat`

| | `DateTimeFormatter` | `SimpleDateFormat` |
|---|---|---|
| 线程安全 | ✅ | ❌ |
| 不可变 | ✅ | ❌ |
| 静态常量 | ✅ | ❌ |
| 新 API | ✅ | ❌（只支持 `Date`） |
| 推荐 | **全部** | 仅遗留代码 |

---

## 6. 常见坑

### 坑 1：`YYYY` 与 `yyyy`

```java
DateTimeFormatter.ofPattern("YYYY-MM-dd").format(LocalDate.of(2024, 12, 30));
// "2025-12-30"  ← 错！
```

**`YYYY` 是周历年**，跨年周会错。**用 `yyyy`**。

**同类坑**：`DD`（一年中的第几天）vs `dd`（月中的第几天）；`mm`（分）vs `MM`（月）。

### 坑 2：`LocalDateTime` 当时间点用

```java
// ❌ 服务器在 UTC+8，用户在美国
LocalDateTime createdAt = LocalDateTime.now();
// 美国用户看到 "2024-01-15 10:30"，实际是他那边的 2024-01-14 21:30

// ✅ 用 Instant
Instant createdAt = Instant.now();
```

### 坑 3：`SimpleDateFormat` 多线程共用

```java
// ❌ 静态 SimpleDateFormat
private static final SimpleDateFormat SDF = new SimpleDateFormat("yyyy-MM-dd");
// 多线程调用 → 结果错乱 / NumberFormatException

// ✅ 用 DateTimeFormatter
private static final DateTimeFormatter FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd");
```

### 坑 4：`ZoneId.of("CST")` 抛异常

```java
ZoneId.of("CST");      // 💥 ZoneRulesException: Unknown time-zone ID: CST
```

**必须用 `Region/City`**：`Asia/Shanghai`、`America/Chicago`。

### 坑 5：用 `equals` 比较 `LocalDate` 和 `LocalDateTime`

```java
LocalDate d = LocalDate.of(2024, 1, 15);
LocalDateTime dt = LocalDateTime.of(2024, 1, 15, 10, 30);

d.equals(dt);       // false（类型不同）
d.isEqual(dt.toLocalDate());    // ✅ true
```

**`isEqual` 只比「时间点」**，`equals` 比「类型 + 值」。

```java
LocalDate a = LocalDate.of(2024, 1, 15);
LocalDate b = LocalDate.of(2024, 1, 15);
a.equals(b);        // ✅ true（同类型）
a.isEqual(b);       // ✅ true
```

**规则**：**同类型用 `equals`，跨类型用 `isEqual`**。

### 坑 6：`Duration.between` 参数顺序

```java
Duration.between(later, earlier);    // 负数！
```

**`Duration.between(start, end)`** = `end - start`。反了就是负值。

### 坑 7：`Period.between` 的「月」不是「总月数」

```java
LocalDate d1 = LocalDate.of(2024, 1, 31);
LocalDate d2 = LocalDate.of(2024, 3, 1);

Period p = Period.between(d1, d2);
p.getMonths();      // 1（不是 2！）
p.getDays();        // 1（31 天 + 1 天 = 1 个月零 1 天）

ChronoUnit.MONTHS.between(d1, d2);    // 1（也是 1）
ChronoUnit.DAYS.between(d1, d2);      // 30
```

**`Period` 是「年 + 月 + 日」的分解**，不是总月数。

### 坑 8：`LocalDate.now()` 在测试中不可控

见 3.5 节，用 `Clock` 注入。

### 坑 9：`DateTimeFormatter` 的 pattern 与 `Locale` 相关

```java
DateTimeFormatter.ofPattern("EEE", Locale.US).format(LocalDate.now());      // "Mon"
DateTimeFormatter.ofPattern("EEE", Locale.CHINA).format(LocalDate.now());   // "星期一"
```

**不指定 `Locale` 时用 `Locale.getDefault()`** → 不同环境结果不同。

**规则**：**显式指定 `Locale`**。

```java
DateTimeFormatter.ofPattern("yyyy-MM-dd", Locale.ROOT);    // 数字格式，用 ROOT
DateTimeFormatter.ofPattern("MMM d", Locale.US);           // 英文月份
```

### 坑 10：`LocalDate.parse` 的格式必须严格匹配 ISO

```java
LocalDate.parse("2024-1-5");        // 💥 DateTimeParseException（必须是 01-05）
LocalDate.parse("2024/01/05");      // 💥
LocalDate.parse("2024-01-05");      // ✅
```

**非 ISO 格式要指定 formatter**：

```java
LocalDate.parse("2024/01/05", DateTimeFormatter.ofPattern("yyyy/MM/dd"));
```

### 坑 11：`Instant` 无法直接格式化成年月日

```java
DateTimeFormatter.ofPattern("yyyy-MM-dd").format(Instant.now());
// 💥 UnsupportedTemporalTypeException: Unsupported field: YearOfEra
```

**因为 `Instant` 没有「年」**（需要时区）。

```java
// ✅ 先转 ZonedDateTime
Instant.now().atZone(ZoneId.of("Asia/Shanghai")).format(fmt);

// ✅ 或用 ISO_INSTANT
DateTimeFormatter.ISO_INSTANT.format(Instant.now());    // "2024-01-15T02:30:00Z"
```

### 坑 12：`Duration` 用于日期会算错（夏令时）

```java
// ❌ 跨夏令时会差 1 小时
Duration.between(date1.atStartOfDay(), date2.atStartOfDay()).toDays();

// ✅ 用 ChronoUnit.DAYS
ChronoUnit.DAYS.between(date1, date2);
```

### 坑 13：`new Date()` 与 `Instant.now()` 精度不同

```java
new Date().getTime();       // 毫秒
Instant.now();              // 纳秒（但实际精度取决于系统）
```

**`Instant` 可能有纳秒部分，写入 `DATETIME(0)` 会四舍五入**。

### 坑 14：MySQL `TIMESTAMP` 的 2038 问题

```sql
-- TIMESTAMP 只有 4 字节，范围 1970-01-01 ~ 2038-01-19
created_at TIMESTAMP;       -- ⚠️ 2038 年后溢出

-- ✅ 用 DATETIME（8 字节，范围 1000-01-01 ~ 9999-12-31）
created_at DATETIME;
```

**MySQL 8.0.28+ 的 `TIMESTAMP` 仍是 4 字节**。

### 坑 15：`LocalDateTime` 与 `Timestamp` 的时区丢失

```java
// JDBC 读 TIMESTAMP 到 LocalDateTime
LocalDateTime ldt = rs.getObject("created_at", LocalDateTime.class);
// 如果数据库存的是 UTC，读出来还是 UTC 的「墙上时间」
// 但 LocalDateTime 没有时区标记 → 无法知道它是 UTC
```

**修**：**用 `OffsetDateTime` 或 `Instant`**。

```java
OffsetDateTime odt = rs.getObject("created_at", OffsetDateTime.class);
```

### 坑 16：`Clock.systemDefaultZone()` 与 `Clock.systemUTC()` 混用

```java
Instant.now(Clock.systemDefaultZone());    // 与 systemUTC 结果相同（Instant 总是 UTC）
LocalDate.now(Clock.systemDefaultZone());  // 用系统时区
LocalDate.now(Clock.systemUTC());          // 用 UTC 时区 ← 可能差一天！
```

**`Instant.now(clock)` 与 clock 的时区无关**（`Instant` 是绝对时间），但 **`LocalDate.now(clock)` 有关**。

### 坑 17：`DateTimeFormatter` 的 `withResolverStyle`

```java
DateTimeFormatter.ofPattern("yyyy-MM-dd")
    .format(LocalDate.of(2024, 2, 29));    // ✅ 2024-02-29（闰年）

// 解析 "2023-02-29"
LocalDate.parse("2023-02-29", DateTimeFormatter.ofPattern("yyyy-MM-dd"));
// 💥 DateTimeParseException（2023 不是闰年）
```

**默认 `ResolverStyle.SMART`**，会做合理性检查。`LENIENT` 会「顺延」（2 月 29 日 → 3 月 1 日）。

### 坑 18：`ZoneOffset` 与 `ZoneId` 混用

```java
ZoneId zone = ZoneOffset.ofHours(8);       // ✅ 可以（ZoneOffset 是 ZoneId 子类）
ZoneOffset offset = ZoneId.of("Asia/Shanghai");    // ❌ 编译错误
```

**`ZoneId` 是抽象，`ZoneOffset` 是它的子类。反向不行**。

---

## 7. 自测

### 概念问

**Q1：`LocalDateTime`、`Instant`、`ZonedDateTime` 有什么区别？什么时候用哪个？**

<details>
<summary>参考答案</summary>

| | `LocalDateTime` | `Instant` | `ZonedDateTime` |
|---|---|---|---|
| 含义 | 日历上的日期+时间 | 宇宙中的时间点 | 时间点 + 时区 |
| 时区 | **无** | UTC（隐含） | 有 |
| 内部 | `LocalDate` + `LocalTime` | `long seconds` + `int nanos` | `LocalDateTime` + `ZoneOffset` + `ZoneId` |
| 能否跨时区比较 | ❌ | ✅ | ✅ |

**关键区别：`LocalDateTime` 不是「时间点」**

```java
LocalDateTime dt = LocalDateTime.of(2024, 1, 15, 10, 30);
```

这个「2024-01-15 10:30」**在北京和在纽约是两个不同的时刻**（相差 13 小时）。所以 `LocalDateTime` **不能**表示「事件发生的时间」。

**选择**：

| 场景 | 类型 |
|---|---|
| 订单创建时间、日志时间 | **`Instant`** |
| 用户预约「明天上午 10 点（纽约）」 | **`ZonedDateTime`** |
| 「每天 9 点开门」 | `LocalTime` |
| 「2024 年 1 月的账期」 | `YearMonth` |
| 生日、节假日 | `LocalDate` |
| 「本地业务时间」（不跨时区） | `LocalDateTime`（谨慎） |

**`LocalDateTime` 的唯一合理用途**：

1. **单一时区的内部系统**（如只服务中国用户的系统）
2. **数据库 `DATETIME` 列映射**（数据库不存时区）
3. **「本地约定时间」**（如「每月 1 号凌晨跑批」）

**但即使是 1，也建议用 `Instant`**——因为服务器时区可能变（容器化后尤其）。

**转换关系**：

```java
Instant instant = Instant.now();

// Instant → ZonedDateTime
ZonedDateTime zdt = instant.atZone(ZoneId.of("Asia/Shanghai"));

// Instant → LocalDateTime（需要时区）
LocalDateTime ldt = LocalDateTime.ofInstant(instant, ZoneId.of("Asia/Shanghai"));

// LocalDateTime → Instant（需要时区）
Instant back = ldt.atZone(ZoneId.of("Asia/Shanghai")).toInstant();

// ZonedDateTime → Instant
Instant i2 = zdt.toInstant();
```

**`LocalDateTime` 转 `Instant` 必须给时区**——这就是它「不是时间点」的证明。

**内存占用**：

```
Instant:        16 字节（long + int + padding）
LocalDate:      24 字节（int year, short month, short day + 对象头）
LocalDateTime:  ~48 字节（两个对象引用）
ZonedDateTime:  ~100+ 字节（含 ZoneRules 引用）
```

**所以 `Instant` 最适合大量存储**（如日志）。

</details>

**Q2：为什么 `DateTimeFormatter` 是线程安全的，而 `SimpleDateFormat` 不是？**

<details>
<summary>参考答案</summary>

**根本原因：`DateTimeFormatter` 是不可变的，`SimpleDateFormat` 是可变的**。

**`SimpleDateFormat` 的问题**：

```java
public class SimpleDateFormat extends DateFormat {
    private Calendar calendar;          // ← 可变状态
    private DateFormatSymbols formatData;
    private NumberFormat numberFormat;
    private StringBuffer buffer;        // ← 解析时的临时缓冲！

    public StringBuffer format(Date date, StringBuffer toAppendTo, FieldPosition pos) {
        // 用内部的 calendar 和 buffer，多线程会互相覆盖
    }
}
```

**竞态的具体表现**：

```java
SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd");

// 线程 A 和 B 同时调用
sdf.format(dateA);    // 线程 A 正在写 sdf.calendar
sdf.format(dateB);    // 线程 B 也在写 sdf.calendar → 覆盖

// 结果：可能得到 "2024-01-15" 或 "2023-12-31" 或抛 NumberFormatException
```

**`DateTimeFormatter` 的设计**：

```java
public final class DateTimeFormatter {      // final
    private final CompositePrinterParser printerParser;    // final
    private final Locale locale;                            // final
    private final DecimalStyle decimalStyle;                // final
    private final ResolverStyle resolverStyle;              // final
    private final Set<TemporalField> resolverFields;        // 不可变
    private final Chrono chrono;                            // final
    private final ZoneId zone;                              // final

    // 所有字段 final，所有方法不修改状态
    public String format(TemporalAccessor temporal) {
        StringBuilder buf = new StringBuilder(32);      // ← 局部变量！
        formatTo(temporal, buf);
        return buf.toString();
    }
}
```

**关键点**：

1. **`final` 类**：不能被继承
2. **所有字段 `final`**：构造后不可变
3. **临时状态用局部变量**：`StringBuilder` 在方法内创建
4. **`formatTo` 返回新的 `Appendable`**：不共享状态

**所以可以安全地定义为静态常量**：

```java
// ✅ 安全
public static final DateTimeFormatter DATE_FMT =
    DateTimeFormatter.ofPattern("yyyy-MM-dd", Locale.ROOT);
```

**`SimpleDateFormat` 的三种修法**：

```java
// ① 每次都 new（简单但慢）
new SimpleDateFormat("yyyy-MM-dd").format(date);

// ② ThreadLocal（老项目常见）
private static final ThreadLocal<SimpleDateFormat> TL =
    ThreadLocal.withInitial(() -> new SimpleDateFormat("yyyy-MM-dd"));
TL.get().format(date);

// ③ 加锁（性能差）
synchronized (SDF) { SDF.format(date); }

// ④ 用 DateTimeFormatter（推荐）
DATE_FMT.format(localDate);
```

**`ThreadLocal` 的坑**：

- **内存泄漏**（线程池里的线程不回收，`ThreadLocal` 一直持有）
- **忘记 `remove()`**

**这就是 `java.time` 的设计哲学**：

> **能用不可变解决，就不用锁。**

**`SimpleDateFormat` 的另一个问题：`setLenient`**

```java
SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd");
sdf.setLenient(true);       // 默认
sdf.parse("2023-02-30");    // → 2023-03-02（自动顺延！）
```

**这是「静默错误」**——用户输入 `2023-02-30`，系统接受并变成 `2023-03-02`。

`DateTimeFormatter` 默认 `ResolverStyle.SMART`，会拒绝非法日期。

</details>

**Q3：`Duration` 和 `Period` 有什么区别？为什么不能混用？**

<details>
<summary>参考答案</summary>

| | `Duration` | `Period` |
|---|---|---|
| 内部 | `long seconds` + `int nanos` | `int years` + `int months` + `int days` |
| 单位 | 精确时间量 | 日历量 |
| 适用类型 | `Instant` / `LocalTime` / `LocalDateTime` / `ZonedDateTime` | `LocalDate` |
| 例子 | 3 小时 20 分 15 秒 | 2 年 3 个月 5 天 |

**为什么不能混用：因为「日历量」和「时间量」不等价**

**例子 1：一个月是几天？**

```java
Period.ofMonths(1);      // 1 个月
// 1 月 → 31 天
// 2 月 → 28 或 29 天
// 4 月 → 30 天
// 无法转成固定的天数！
```

**`Period` 没有 `toDays()`**（只有 `getDays()` 取「日」部分）。

```java
Period.ofMonths(1).toDays();    // ❌ 没有这个方法
```

**例子 2：一天是几小时？**

```java
Duration.ofDays(1).toHours();    // 24（总是 24）
// 但在夏令时切换日，实际是 23 或 25 小时
```

**`Duration.ofDays(1)` 固定是 24 小时**，不是「日历上的一天」。

**例子 3：跨夏令时的实际差异**

```java
ZoneId ny = ZoneId.of("America/New_York");

// 2024-03-10 是夏令时开始（凌晨 2 点跳到 3 点）
LocalDate d1 = LocalDate.of(2024, 3, 9);
LocalDate d2 = LocalDate.of(2024, 3, 11);

// 日历上：2 天
ChronoUnit.DAYS.between(d1, d2);        // 2
Period.between(d1, d2).getDays();       // 2

// 实际经过的时间：47 小时（少了 1 小时）
ZonedDateTime z1 = d1.atStartOfDay(ny);
ZonedDateTime z2 = d2.atStartOfDay(ny);
Duration.between(z1, z2).toHours();     // 47

// 如果用 Duration 算「天数」
Duration.between(z1, z2).toDays();      // 1（47/24 = 1）
// ⚠️ 得到 1 天，但日历上是 2 天！
```

**这就是「不能混用」的原因**。

**正确用法**：

```java
// 「日历上有几天」→ ChronoUnit.DAYS 或 Period
long calendarDays = ChronoUnit.DAYS.between(startDate, endDate);

// 「实际过了多少时间」→ Duration
Duration elapsed = Duration.between(startInstant, endInstant);

// 「用户生日到今天的年龄」→ Period
Period age = Period.between(birthday, today);
int years = age.getYears();
```

**`Duration` 与「日」的陷阱**：

```java
Duration.ofDays(1).equals(Duration.ofHours(24));    // true
// Duration 的「天」就是 24 小时，与日历无关
```

**`Period` 的规范化**：

```java
Period.of(0, 15, 0);        // 15 个月
// 不自动转成 1 年 3 个月

Period.of(0, 15, 0).normalized();    // P1Y3M（1 年 3 个月）
```

**`normalized()` 只处理「月 → 年」**（12 个月 = 1 年），**不处理「日 → 月」**（因为月的天数不固定）。

**实践建议**：

```java
// ✅ 算天数差
long days = ChronoUnit.DAYS.between(d1, d2);

// ✅ 算年龄
Period age = Period.between(birthday, today);

// ✅ 算耗时
Duration elapsed = Duration.between(start, end);

// ❌ 不要用 Duration 算日历天数
Duration.between(d1.atStartOfDay(), d2.atStartOfDay()).toDays();

// ❌ 不要用 Period 算精确耗时
```

</details>

### 对比问

**Q4：数据库存时间，用 `DATETIME` 还是 `TIMESTAMP`？Java 侧用 `LocalDateTime` 还是 `Instant`？**

<details>
<summary>参考答案</summary>

**这两个问题要一起答，因为它们是连动的**。

**MySQL 的 `DATETIME` vs `TIMESTAMP`**：

| | `DATETIME` | `TIMESTAMP` |
|---|---|---|
| 字节 | 8 | 4 |
| 范围 | 1000-01-01 ~ 9999-12-31 | 1970-01-01 ~ **2038-01-19** |
| 时区 | **不转换**（存字面值） | **按会话时区转换**（内部存 UTC） |
| 默认值 | 无 | `CURRENT_TIMESTAMP` |
| 自动更新 | 无 | `ON UPDATE CURRENT_TIMESTAMP` |
| 2038 问题 | ❌ | ✅ 有 |

**`TIMESTAMP` 的时区行为**：

```sql
SET time_zone = '+08:00';
INSERT INTO t (created_at) VALUES ('2024-01-15 10:30:00');
-- 内部存 UTC: 2024-01-15 02:30:00

SET time_zone = '+00:00';
SELECT created_at FROM t;
-- 返回 2024-01-15 02:30:00（按新会话时区转换）
```

**`DATETIME` 的行为**：

```sql
SET time_zone = '+08:00';
INSERT INTO t (created_at) VALUES ('2024-01-15 10:30:00');
-- 内部存 2024-01-15 10:30:00（字面值）

SET time_zone = '+00:00';
SELECT created_at FROM t;
-- 返回 2024-01-15 10:30:00（不变）
```

**推荐组合**：

| 场景 | MySQL | Java |
|---|---|---|
| **事件发生时刻**（订单创建、日志） | **`TIMESTAMP`**（或 `DATETIME` + 应用层存 UTC） | **`Instant`** |
| **本地业务日期**（账期、生日） | `DATE` | `LocalDate` |
| **本地业务时间**（营业时间） | `TIME` | `LocalTime` |
| **用户本地约定时间** | `DATETIME` + 单独存时区 | `ZonedDateTime` |

**为什么推荐 `TIMESTAMP` + `Instant`**：

1. **语义一致**：都是「时间点」
2. **时区安全**：内部都是 UTC
3. **跨时区正确**：换个时区读还是同一时刻

**2038 问题的规避**：

```sql
-- ❌ 2038 年溢出
created_at TIMESTAMP;

-- ✅ 用 DATETIME(3) + 应用层保证存 UTC
created_at DATETIME(3) NOT NULL;
```

**或者用 `BIGINT` 存毫秒**（最简单可靠）：

```sql
created_at BIGINT NOT NULL COMMENT '毫秒时间戳'
```

```java
order.setCreatedAt(System.currentTimeMillis());
// 或
order.setCreatedAt(Instant.now().toEpochMilli());
```

**优点**：

- 无时区问题
- 无 2038 问题
- 排序、比较高效

**缺点**：

- 数据库里不可读
- 无法用 SQL 的日期函数

**折中方案**：

```sql
-- 两列：一列给程序用，一列给人看
created_at_ms BIGINT NOT NULL,
created_at_display DATETIME GENERATED ALWAYS AS (
    FROM_UNIXTIME(created_at_ms / 1000)
) STORED
```

**Java 侧的选择**：

```java
// ✅ 推荐：Instant
@Entity
public class Order {
    @Column(nullable = false, updatable = false)
    private Instant createdAt;
}

// ⚠️ 可接受：LocalDateTime（单时区系统）
private LocalDateTime createdAt;

// ❌ 避免：Date / Calendar
private Date createdAt;
```

**`Instant` 与 MySQL 的映射**：

```java
// JDBC 4.2
ps.setObject(1, instant);               // 需要驱动支持
rs.getObject(1, Instant.class);         // ✅ MySQL Connector/J 8.0.23+

// 手动转换（兼容性更好）
ps.setTimestamp(1, Timestamp.from(instant));
Timestamp ts = rs.getTimestamp(1);
Instant instant = ts.toInstant();
```

**Hibernate 6 的映射**：

```java
// 默认映射到 TIMESTAMP（含时区）
private Instant createdAt;

// 可用 @JdbcTypeCode 指定
@JdbcTypeCode(SqlTypes.TIMESTAMP)
private Instant createdAt;
```

**`LocalDateTime` 的隐患**：

```java
// 服务器时区从 +08:00 改成 UTC（容器迁移）
LocalDateTime createdAt = LocalDateTime.now();
// 老数据是东八区时间，新数据是 UTC 时间
// 混在一起无法区分！
```

**这就是为什么即使单时区系统也推荐 `Instant`**。

**总结建议**：

```
新项目：
  数据库：TIMESTAMP（无 2038 顾虑）或 DATETIME(3) + 存 UTC
  Java：  Instant
  展示：  转 ZonedDateTime 按用户时区格式化

老项目：
  保持现状，边界处转换
  不要混用 Date 和 java.time
```

</details>

**Q5：`LocalDate.now()` 在单元测试中怎么控制？**

<details>
<summary>参考答案</summary>

**三种方案，推荐 `Clock` 注入**。

**方案 1：`Clock` 注入（推荐）**

```java
@Service
public class SubscriptionService {
    private final Clock clock;
    private final SubscriptionRepository repo;

    public SubscriptionService(Clock clock, SubscriptionRepository repo) {
        this.clock = clock;
        this.repo = repo;
    }

    public boolean isExpired(Subscription sub) {
        return sub.getEndDate().isBefore(LocalDate.now(clock));
    }
}
```

**生产配置**：

```java
@Configuration
public class ClockConfig {
    @Bean
    public Clock clock() {
        return Clock.systemUTC();       // 或 systemDefaultZone()
    }
}
```

**测试**：

```java
@Test
void shouldBeExpiredAfterEndDate() {
    Clock fixed = Clock.fixed(
        Instant.parse("2024-01-15T00:00:00Z"),
        ZoneOffset.UTC
    );
    SubscriptionService service = new SubscriptionService(fixed, repo);

    Subscription sub = new Subscription(LocalDate.of(2024, 1, 14));
    assertThat(service.isExpired(sub)).isTrue();
}
```

**优点**：

- 不依赖 mock 框架
- 不破坏并行测试
- `java.time` 原生支持（所有 `now()` 都有 `now(Clock)` 重载）

**常见错误**：

```java
// ❌ 用 Clock.systemDefaultZone() 但测试用 UTC
Clock.systemDefaultZone();      // 生产
Clock.fixed(..., ZoneOffset.UTC);   // 测试
// → LocalDate.now(clock) 结果不同！

// ✅ 统一用 UTC
Clock.systemUTC();
```

**方案 2：`Clock.offset`（模拟时间流逝）**

```java
@Test
void shouldExpireAfter30Days() {
    Clock base = Clock.fixed(Instant.parse("2024-01-01T00:00:00Z"), ZoneOffset.UTC);
    Clock after30Days = Clock.offset(base, Duration.ofDays(30));

    SubscriptionService s1 = new SubscriptionService(base, repo);
    SubscriptionService s2 = new SubscriptionService(after30Days, repo);

    Subscription sub = s1.create();
    assertThat(s2.isExpired(sub)).isTrue();
}
```

**方案 3：可变的 Clock（模拟时间推进）**

```java
public class MutableClock extends Clock {
    private Instant instant;
    private final ZoneId zone;

    public MutableClock(Instant instant, ZoneId zone) {
        this.instant = instant;
        this.zone = zone;
    }

    public void advance(Duration d) { instant = instant.plus(d); }

    @Override public ZoneId getZone() { return zone; }
    @Override public Clock withZone(ZoneId z) { return new MutableClock(instant, z); }
    @Override public Instant instant() { return instant; }
}

// 测试
MutableClock clock = new MutableClock(Instant.parse("2024-01-01T00:00:00Z"), ZoneOffset.UTC);
SubscriptionService service = new SubscriptionService(clock, repo);

Subscription sub = service.create();
clock.advance(Duration.ofDays(31));
assertThat(service.isExpired(sub)).isTrue();
```

**方案 4：`mockStatic`（不推荐）**

```java
try (MockedStatic<LocalDate> mocked = mockStatic(LocalDate.class)) {
    mocked.when(LocalDate::now).thenReturn(LocalDate.of(2024, 1, 15));
    // ...
}
```

**缺点**：

- **性能差**（每次 mock 都要重新定义类）
- **破坏并行测试**（静态 mock 是全局的）
- **必须 `try-with-resources`**（否则污染其他测试）
- **`LocalDate.now(Clock)` 不会被 mock**（只 mock 无参版本）

**方案 5：重构为「参数传入」**

```java
// ❌ 依赖 now()
public boolean isExpired(Subscription sub) {
    return sub.getEndDate().isBefore(LocalDate.now());
}

// ✅ 时间作为参数
public boolean isExpired(Subscription sub, LocalDate today) {
    return sub.getEndDate().isBefore(today);
}

// 调用方
service.isExpired(sub, LocalDate.now());
```

**优点**：**纯函数，最好测**。

**缺点**：调用方要传时间（可能很多层）。

**方案对比**：

| 方案 | 侵入性 | 可测性 | 并行安全 | 推荐 |
|---|---|---|---|---|
| `Clock` 注入 | 中 | ✅ | ✅ | **✅ 首选** |
| 参数传入 | 高 | ✅✅ | ✅ | 简单场景 |
| `MutableClock` | 中 | ✅ | ✅ | 需要时间推进 |
| `mockStatic` | 低 | ⚠️ | ❌ | 不推荐 |

**Spring 的 `Clock` Bean 实践**：

```java
@Configuration
public class TimeConfig {
    @Bean
    @ConditionalOnMissingBean
    public Clock clock() {
        return Clock.systemUTC();
    }
}
```

**测试里覆盖**：

```java
@TestConfiguration
public class TestClockConfig {
    @Bean
    @Primary
    public Clock testClock() {
        return Clock.fixed(Instant.parse("2024-01-15T00:00:00Z"), ZoneOffset.UTC);
    }
}
```

**注意**：**`Clock` 的时区很重要**。

```java
Clock.systemUTC();                      // LocalDate.now(clock) 用 UTC 日期
Clock.systemDefaultZone();              // 用系统时区日期
// 在 UTC+8，晚上 8 点后两者日期不同！
```

**建议**：**生产用 `Clock.systemUTC()`，业务代码里如果要用「本地日期」，显式转换**：

```java
LocalDate today = LocalDate.now(clock.withZone(ZoneId.of("Asia/Shanghai")));
```

**这样「用哪个时区的日期」是显式的**，不会被服务器配置影响。

</details>

### 场景问

**Q6：你需要实现「每月 1 号凌晨 2 点执行对账任务」，用 `java.time` 怎么写？要注意什么？**

<details>
<summary>参考答案</summary>

**核心问题**：「每月 1 号凌晨 2 点」是**本地日历时间**，不是固定时长。

**用 `ZonedDateTime` + `TemporalAdjusters`**：

```java
public class MonthlyReconciliationJob {

    private final ZoneId zone;      // 业务时区，如 Asia/Shanghai

    public MonthlyReconciliationJob(ZoneId zone) {
        this.zone = zone;
    }

    /** 计算下一次执行时间 */
    public ZonedDateTime nextRun(ZonedDateTime now) {
        ZonedDateTime candidate = now
            .with(TemporalAdjusters.firstDayOfNextMonth())    // 下个月 1 号
            .withHour(2).withMinute(0).withSecond(0).withNano(0);

        // 如果算出来的还没到，就是它；否则再往后一个月
        return candidate.isAfter(now) ? candidate : nextRun(candidate);
    }
}
```

**验证**：

```java
ZoneId zone = ZoneId.of("Asia/Shanghai");
MonthlyReconciliationJob job = new MonthlyReconciliationJob(zone);

ZonedDateTime now = ZonedDateTime.of(2024, 1, 15, 10, 30, 0, 0, zone);
job.nextRun(now);    // 2024-02-01T02:00+08:00[Asia/Shanghai]
```

**需要注意的 5 个点**：

**① 夏令时导致的「时间不存在」**

有些时区在夏令时切换时，凌晨 2 点会「跳过」：

```java
ZoneId ny = ZoneId.of("America/New_York");
// 2024-03-10 02:00 ~ 03:00 不存在

ZonedDateTime.of(2024, 3, 10, 2, 0, 0, 0, ny);
// → 自动调整为 2024-03-10T03:00-04:00[America/New_York]
```

**`ZonedDateTime.of` 会自动调整**（不抛异常）。**这是好事，但要知道会发生**。

**如果任务必须在「2 点」执行**，需要检测：

```java
LocalDateTime desired = LocalDateTime.of(2024, 3, 10, 2, 0);
ZonedDateTime actual = desired.atZone(ny);

if (!actual.toLocalDateTime().equals(desired)) {
    // 该时刻在本地不存在，需要决定策略：
    // - 提前到 01:59
    // - 延后到 03:00
    // - 跳过本月
}
```

**② 夏令时导致的「时间重复」**

```java
ZoneId ny = ZoneId.of("America/New_York");
// 2024-11-03 01:00 ~ 02:00 出现两次（EDT 和 EST）

ZonedDateTime.of(2024, 11, 3, 1, 30, 0, 0, ny);
// → 默认用 EDT（第一次），即 2024-11-03T01:30-04:00

// 如果要第二次
ZonedDateTime.of(2024, 11, 3, 1, 30, 0, 0, ny)
    .withLaterOffsetAtOverlap();      // → -05:00
```

**任务会执行两次吗**？取决于调度框架。**Quartz / Spring `@Scheduled` 通常只执行一次**（按第一次）。

**③ 服务器重启导致漏执行**

```java
// ❌ 单纯用 ScheduledExecutorService
scheduler.scheduleAtFixedRate(task, delay, 30, TimeUnit.DAYS);
// 重启后重新计时 → 可能错过 1 号

// ✅ 用 cron 表达式（Spring）
@Scheduled(cron = "0 0 2 1 * ?", zone = "Asia/Shanghai")
public void reconcile() { }
```

**Spring 的 `zone` 参数很关键**：

```java
@Scheduled(cron = "0 0 2 1 * ?", zone = "Asia/Shanghai")
// 不写 zone → 用服务器默认时区 → 容器里可能是 UTC
```

**④ 任务本身耗时超过周期**

```java
// ❌ 如果对账要跑 3 小时，且每天跑一次
@Scheduled(cron = "0 0 2 * * ?")
// 不会重叠（Spring 默认单线程）

// 但如果配置了多线程
@Configuration
@EnableScheduling
public class ScheduleConfig implements SchedulingConfigurer {
    public void configureTasks(ScheduledTaskRegistrar registrar) {
        registrar.setScheduler(Executors.newScheduledThreadPool(4));
        // ⚠️ 现在同一任务可能重叠
    }
}
```

**修**：加分布式锁或状态标记。

```java
@Scheduled(cron = "0 0 2 1 * ?", zone = "Asia/Shanghai")
public void reconcile() {
    if (!lock.tryLock("reconcile", Duration.ofHours(6))) {
        log.warn("对账任务已在执行，跳过");
        return;
    }
    try {
        doReconcile();
    } finally {
        lock.unlock("reconcile");
    }
}
```

**⑤ 补跑机制**

**任务失败或漏跑要能补**：

```java
public record ReconcileTask(YearMonth month, TaskStatus status) { }

@Scheduled(cron = "0 0 2 1 * ?", zone = "Asia/Shanghai")
public void scheduleMonthly() {
    YearMonth lastMonth = YearMonth.now(clock).minusMonths(1);
    taskRepo.save(new ReconcileTask(lastMonth, TaskStatus.PENDING));
}

// 另一个任务：扫描未完成的任务
@Scheduled(fixedDelay = 60_000)
public void processPending() {
    taskRepo.findPending().forEach(this::reconcile);
}
```

**完整实现**：

```java
@Component
public class MonthlyReconciliationJob {

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");
    private final Clock clock;

    public MonthlyReconciliationJob(Clock clock) { this.clock = clock; }

    @Scheduled(cron = "0 0 2 1 * ?", zone = "Asia/Shanghai")
    public void run() {
        YearMonth target = YearMonth.now(clock.withZone(ZONE)).minusMonths(1);
        log.info("开始对账：{}", target);

        try {
            doReconcile(target);
            log.info("对账完成：{}", target);
        } catch (Exception e) {
            log.error("对账失败：{}", target, e);
            // 记录到失败表，等补跑
            failureRepo.save(new ReconcileFailure(target, e.getMessage()));
        }
    }

    private void doReconcile(YearMonth month) {
        LocalDate start = month.atDay(1);
        LocalDate end = month.atEndOfMonth();
        // ...
    }
}
```

**`YearMonth` 的便利方法**：

```java
YearMonth ym = YearMonth.of(2024, 2);
ym.atDay(1);                // 2024-02-01
ym.atEndOfMonth();          // 2024-02-29
ym.lengthOfMonth();         // 29
ym.isLeapYear();            // true
ym.plusMonths(1);           // 2024-03
```

**这是「月度任务」的最佳类型**——比 `LocalDate` 更精确地表达「一个月」。

**测试**：

```java
@Test
void shouldRunOnFirstDayOfNextMonth() {
    Clock fixed = Clock.fixed(
        Instant.parse("2024-01-15T02:00:00Z"), ZONE);
    // 2024-01-15T10:00+08:00

    // 验证 nextRun 逻辑
    ZonedDateTime next = job.nextRun(ZonedDateTime.now(fixed));
    assertThat(next).isEqualTo(
        ZonedDateTime.of(2024, 2, 1, 2, 0, 0, 0, ZONE));
}
```

**检查清单**：

| 检查项 | 说明 |
|---|---|
| ✅ 显式指定时区 | `zone = "Asia/Shanghai"`，不依赖服务器默认 |
| ✅ 用 `YearMonth` 表达「月」 | 比 `LocalDate` 语义清晰 |
| ✅ 用 `Clock` 注入 | 测试可控 |
| ✅ 处理夏令时 | 检测「时间不存在/重复」 |
| ✅ 幂等 + 补跑 | 失败可重试 |
| ✅ 分布式锁 | 多实例部署时防重复 |
| ✅ 监控告警 | 任务失败要能发现 |

</details>

**Q7：接口返回的时间字段，前端显示差了 8 小时。为什么？怎么修？**

<details>
<summary>参考答案</summary>

**最常见原因：后端用 `LocalDateTime` + 数据库存 UTC，序列化时没有时区信息**。

**逐层排查**：

**① 数据库层**

```sql
-- 存的是 UTC 还是本地时间？
SELECT created_at, @@session.time_zone FROM orders LIMIT 1;
```

**如果是 `TIMESTAMP`**：内部存 UTC，按会话时区转换。
**如果是 `DATETIME`**：存字面值，不转换。

**② JDBC 层**

```java
// ❌ 用 LocalDateTime 读 TIMESTAMP
LocalDateTime ldt = rs.getObject("created_at", LocalDateTime.class);
// 驱动按 JVM 默认时区转换 → 得到「本地墙上时间」
// 但 LocalDateTime 没有时区标记，后续无法还原
```

**③ 序列化层**

```java
// ❌ 输出 LocalDateTime
{"createdAt": "2024-01-15T10:30:00"}
// 前端 new Date("2024-01-15T10:30:00")
// 浏览器按「本地时区」解析 → 如果用户在 UTC+8，得到 2024-01-15 10:30 +08:00
// 但如果后端是 UTC 时间，就差了 8 小时
```

**④ 前端层**

```javascript
// ❌ 无时区的字符串
new Date("2024-01-15T10:30:00");       // 按浏览器本地时区解析
new Date("2024-01-15T10:30:00Z");      // 按 UTC 解析 ✅
```

**根本原因**：**`LocalDateTime` 序列化后没有时区信息，前端只能猜**。

**修法 1：用 `Instant`（推荐）**

```java
public record OrderDto(Instant createdAt) { }
```

```json
{"createdAt": "2024-01-15T02:30:00Z"}
```

```javascript
new Date("2024-01-15T02:30:00Z").toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' });
// "2024/1/15 10:30:00"
```

**`Instant` 序列化为 ISO-8601 UTC 格式（带 `Z`）**，前端能正确解析。

**修法 2：用 `OffsetDateTime`**

```java
public record OrderDto(OffsetDateTime createdAt) { }
```

```json
{"createdAt": "2024-01-15T10:30:00+08:00"}
```

**带偏移量**，前端也能正确解析。

**修法 3：`LocalDateTime` + 显式格式化 + 文档约定**

```java
public record OrderDto(
    @JsonFormat(pattern = "yyyy-MM-dd HH:mm:ss", timezone = "Asia/Shanghai")
    LocalDateTime createdAt
) { }
```

```json
{"createdAt": "2024-01-15 10:30:00"}
```

**问题**：**前端仍然不知道时区**，只能靠「约定」（如「所有时间都是北京时间」）。

**只在「纯中国业务」时勉强可用**。

**修法 4：时间戳（最简单）**

```java
public record OrderDto(long createdAt) { }      // 毫秒时间戳
```

```json
{"createdAt": 1705285800000}
```

```javascript
new Date(1705285800000).toLocaleString('zh-CN');
```

**优点**：无歧义、无时区问题、前端处理简单。
**缺点**：不可读（调试时要转换）。

**Jackson 全局配置（关键）**：

```java
@Configuration
public class JacksonConfig {
    @Bean
    public Jackson2ObjectMapperBuilderCustomizer jsonCustomizer() {
        return builder -> {
            builder.serializers(new LocalDateTimeSerializer(
                DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")));
            builder.deserializers(new LocalDateTimeDeserializer(
                DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")));
        };
    }
}
```

**或 `application.yml`**：

```yaml
spring:
  jackson:
    serialization:
      write-dates-as-timestamps: false    # 输出 ISO 字符串而不是数字
    time-zone: Asia/Shanghai              # ⚠️ 只影响 Date，不影响 java.time
```

**`spring.jackson.time-zone` 的坑**：

> **它只影响 `java.util.Date` / `Calendar`，对 `java.time` 无效**。

**`java.time` 的时区由对象自己决定**（`Instant` 是 UTC，`LocalDateTime` 无时区）。

**完整的排查流程**：

```
① 确认数据库里存的是什么
   SELECT created_at FROM orders LIMIT 1;
   -- 2024-01-15 02:30:00（UTC）还是 10:30:00（北京）？

② 确认 JDBC 读出来是什么
   log.info("raw: {}", rs.getObject("created_at"));
   log.info("as Instant: {}", rs.getObject("created_at", Instant.class));
   log.info("as LocalDateTime: {}", rs.getObject("created_at", LocalDateTime.class));

③ 确认序列化输出
   log.info("json: {}", objectMapper.writeValueAsString(dto));

④ 确认前端解析
   浏览器 Console: new Date("...")
```

**推荐方案（新项目）**：

```java
// 实体
@Entity
public class Order {
    @Column(nullable = false, updatable = false)
    private Instant createdAt;
}

// DTO
public record OrderDto(Instant createdAt) { }

// 输出
{"createdAt": "2024-01-15T02:30:00Z"}

// 前端
new Date(dto.createdAt).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' });
```

**如果前端只能接受「yyyy-MM-dd HH:mm:ss」**：

```java
public record OrderDto(
    @JsonFormat(shape = JsonFormat.Shape.STRING,
                pattern = "yyyy-MM-dd HH:mm:ss",
                timezone = "Asia/Shanghai")
    Instant createdAt
) { }
```

```json
{"createdAt": "2024-01-15 10:30:00"}
```

**注意**：`@JsonFormat` 的 `timezone` 对 `Instant` **有效**（Jackson 会先转成该时区的 `ZonedDateTime` 再格式化）。

**`Instant` + `@JsonFormat` 的行为**：

```java
Instant i = Instant.parse("2024-01-15T02:30:00Z");

// 不指定 timezone → 按 UTC 格式化
{"createdAt": "2024-01-15 02:30:00"}

// 指定 timezone=Asia/Shanghai → 按东八区格式化
{"createdAt": "2024-01-15 10:30:00"}
```

**这是「后端转时区」的方案**——前端直接展示，不需要处理。

**缺点**：如果用户不在东八区，显示的是北京时间而不是他的本地时间。

**三种方案的取舍**：

| 方案 | 输出 | 前端需要做什么 | 多时区支持 |
|---|---|---|---|
| `Instant`（无 `@JsonFormat`） | `2024-01-15T02:30:00Z` | 自己转本地时区 | ✅ |
| `Instant` + `@JsonFormat(timezone)` | `2024-01-15 10:30:00` | 直接展示 | ❌ |
| 时间戳 | `1705285800000` | `new Date()` | ✅ |

**选择**：

- **国际化产品** → `Instant`（ISO 格式）
- **国内产品** → `Instant` + `@JsonFormat(timezone="Asia/Shanghai")`（省事）
- **移动端/小程序** → 时间戳（解析成本最低）

**最后：一定要在 API 文档里写清楚时区约定**。

```yaml
# OpenAPI
createdAt:
  type: string
  format: date-time
  description: 订单创建时间（UTC，ISO-8601）
  example: "2024-01-15T02:30:00Z"
```

**「差 8 小时」的绝大多数原因是「没约定」或「约定没写下来」**。

</details>

---

## 8. 延伸阅读

| 想深入 | 看什么 |
|---|---|
| 不可变对象 | 本卷第 8 章 |
| `equals` 与 `compareTo` | 本卷第 5 章 2.5 |
| 时区与夏令时 | IANA tzdata 文档 |
| JSR-310 规范 | `javax.time` 规范（Joda-Time 作者） |
| MySQL 日期类型 | MySQL 官方文档 11.2 |
| 《Java 时间 API 最佳实践》 | Oracle 官方教程 |

---

**下一章** → [第 10 章 · `BigDecimal` 与金额计算](10-BigDecimal与金额计算.md)