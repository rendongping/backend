# 第 3 章 · JUnit 5、Mockito 与 Spring 测试

> **一句话结论**：测试应验证可观察行为：普通规则用 JUnit 5，外部协作者用 Mockito 隔离，Spring 切片测试只加载当前层所需上下文；不要用大量 mock 复制实现细节。

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| Maven `test` scope 是什么 | [第 1 章](01-Maven与依赖管理.md) |
| 接口和实现为什么能解耦 | 第 2 卷抽象类与接口 |
| 受检异常与非受检异常如何声明 | 第 2 卷异常体系 |

## 1. 它解决什么问题

手工点几组输入只能证明当时没有发现问题。自动化测试把边界、异常和回归场景固化为可重复执行的验收标准。

一个可读测试通常包含：

```text
Arrange：准备输入和协作者
Act：执行被测行为
Assert：验证结果、异常或关键交互
```

## 2. 核心原理

### 2.1 JUnit 5 的组成

- JUnit Platform：发现和执行测试。
- JUnit Jupiter：编写 `@Test` 等现代测试的 API。
- JUnit Vintage：兼容旧版 JUnit 测试，新的测试不需要依赖它。

### 2.2 单元、切片和集成测试

| 类型 | 加载范围 | 适合验证 |
|---|---|---|
| 单元测试 | 一个类及少量真实协作者 | 计算、状态流转、边界条件 |
| Mockito 测试 | 被测类 + mock 协作者 | 与数据库、远程服务等协作逻辑 |
| Spring 切片测试 | 指定 Web/数据层上下文 | MVC 映射、校验、序列化 |
| 集成测试 | 较完整应用及真实基础设施 | 事务、SQL、容器集成 |

## 3. 正确用法

### 3.1 非 Boot Maven 工程依赖

以下是 `pom.xml` 中需要加入的片段；JUnit BOM 管理同组版本：

```xml
<dependencyManagement>
  <dependencies>
    <dependency>
      <groupId>org.junit</groupId>
      <artifactId>junit-bom</artifactId>
      <version>5.11.4</version>
      <type>pom</type>
      <scope>import</scope>
    </dependency>
  </dependencies>
</dependencyManagement>
<dependencies>
  <dependency>
    <groupId>org.junit.jupiter</groupId>
    <artifactId>junit-jupiter</artifactId>
    <scope>test</scope>
  </dependency>
  <dependency>
    <groupId>org.mockito</groupId>
    <artifactId>mockito-junit-jupiter</artifactId>
    <version>5.14.2</version>
    <scope>test</scope>
  </dependency>
</dependencies>
```

Spring Boot 工程通常直接引入 `spring-boot-starter-test`，版本由 Boot BOM 管理。

### 3.2 JUnit 5 完整示例

```java
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import static org.junit.jupiter.api.Assertions.assertEquals;

class ShippingFeeTest {

    @ParameterizedTest
    @CsvSource({"0, 0", "99, 10", "100, 0", "101, 0"})
    @DisplayName("满 100 元免运费")
    void calculatesFee(int amount, int expected) {
        assertEquals(expected, ShippingFee.calculate(amount));
    }
}
```

对应的被测类：

```java
final class ShippingFee {
    private ShippingFee() {
    }

    static int calculate(int amount) {
        if (amount < 0) {
            throw new IllegalArgumentException("金额不能为负");
        }
        return amount >= 100 ? 0 : (amount == 0 ? 0 : 10);
    }
}
```

两个文件分别放在 `src/test/java/ShippingFeeTest.java` 和 `src/main/java/ShippingFee.java`，执行 `mvn test`。此示例展示参数化边界；还应为负金额补一个 `assertThrows` 测试。

### 3.3 Mockito 隔离外部协作者

```java
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class PriceServiceTest {
    @Mock
    ExchangeRateClient exchangeRateClient;

    @InjectMocks
    PriceService priceService;

    @Test
    void convertsUsingRemoteRate() {
        when(exchangeRateClient.currentRate()).thenReturn(7.0);

        assertEquals(70.0, priceService.usdToCny(10.0));
    }
}
```

被测类与协作者：

```java
interface ExchangeRateClient {
    double currentRate();
}

class PriceService {
    private final ExchangeRateClient exchangeRateClient;

    PriceService(ExchangeRateClient exchangeRateClient) {
        this.exchangeRateClient = exchangeRateClient;
    }

    double usdToCny(double usd) {
        return usd * exchangeRateClient.currentRate();
    }
}
```

这里验证的是 PriceService 如何使用汇率，而不是 Mockito 本身。若真实协作者简单且稳定，优先使用真实对象通常更清晰。

### 3.4 Spring MVC 切片测试

片段展示测试结构，运行还需要对应 Controller、校验规则和 Boot 工程：

```java
@WebMvcTest(UserController.class)
class UserControllerTest {
    @Autowired
    MockMvc mockMvc;

    @MockitoBean
    UserService userService;

    @Test
    void rejectsBlankName() throws Exception {
        mockMvc.perform(post("/users")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"\"}"))
            .andExpect(status().isBadRequest());
    }
}
```

Boot 3.4 起使用 `@MockitoBean`；更早 Boot 3.x 版本使用 `@MockBean`。需要验证真实 SQL、事务和数据库约束时，使用测试数据库或 Testcontainers，不用 H2 行为代替所有 MySQL 特性。

## 4. 版本对照

| 旧写法 | 当前建议 |
|---|---|
| JUnit 4 `@Before` / `@After` | JUnit 5 `@BeforeEach` / `@AfterEach` |
| `@RunWith(MockitoJUnitRunner.class)` | `@ExtendWith(MockitoExtension.class)` |
| `@MockBean` | Boot 3.4+ 使用 `@MockitoBean` |
| 只测 `public` 方法的所有分支实现 | 测可观察行为与重要边界，避免绑定私有实现 |

## 5. 对比与选型

| 场景 | 建议 |
|---|---|
| 金额、日期、状态机 | 普通 JUnit + 参数化测试 |
| 远程 HTTP 失败处理 | mock 或本地 fake HTTP 服务 |
| MVC 参数和状态码 | `@WebMvcTest` + MockMvc |
| MySQL 锁、事务、执行计划 | 真实 MySQL 集成实验 |
| 并发概率问题 | 可重复协调的并发测试 + 压测，不能依赖偶然失败 |

## 6. 常见坑

1. **mock 一切**：测试只剩对 mock 的验证，重构时大面积失效。
2. **只测成功路径**：空值、边界、异常、超时和重复调用才容易暴露问题。
3. **用 `@SpringBootTest` 跑所有小规则**：启动慢且失败定位困难。
4. **测试共享可变状态**：执行顺序改变结果，应每个测试独立准备数据。
5. **用 H2 验证 MySQL 特有 SQL**：方言、锁和执行计划可能不同。

## 7. 自测

1. 为什么金额计算通常不需要 Mockito？
2. `@WebMvcTest` 和 `@SpringBootTest` 的成本与用途有何不同？
3. 为什么验证 MyBatis 的 MySQL 锁行为不能只使用 H2？
4. 什么情况下应该写 `verify()`？

**参考答案**：

1. 它没有外部协作者，直接验证输入输出最简单可靠。
2. 前者只加载 MVC 相关切片，适合 Web 层；后者加载更完整上下文，适合跨层集成。
3. 数据库方言、锁和优化器行为不同，H2 结果不能代表 MySQL。
4. 关键交互本身就是需求时，例如必须调用一次审计或不得调用支付接口；不要为每个内部调用都加 verify。

## 8. 延伸阅读

- [JUnit 5 User Guide](https://junit.org/junit5/docs/current/user-guide/)
- [Mockito 官方站点](https://site.mockito.org/)
- [Spring Boot 测试文档](https://docs.spring.io/spring-boot/reference/testing/index.html)
- [下一章：日志与编码规范](04-日志与编码规范.md)

**下一章** → [日志与编码规范](04-日志与编码规范.md)
