package manual.labs;

import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.stream.Collectors;

public final class StrategyDemo {
    private StrategyDemo() {
    }

    interface DiscountPolicy {
        String type();

        int discount(int original);
    }

    static final class VipDiscount implements DiscountPolicy {
        @Override
        public String type() {
            return "VIP";
        }

        @Override
        public int discount(int original) {
            return original * 9 / 10;
        }
    }

    static final class NoDiscount implements DiscountPolicy {
        @Override
        public String type() {
            return "NONE";
        }

        @Override
        public int discount(int original) {
            return original;
        }
    }

    static final class DiscountCalculator {
        private final Map<String, DiscountPolicy> policies;

        DiscountCalculator(List<DiscountPolicy> policies) {
            this.policies = policies.stream().collect(Collectors.toUnmodifiableMap(
                    DiscountPolicy::type, Function.identity()));
        }

        int calculate(String type, int original) {
            DiscountPolicy policy = policies.get(type);
            if (policy == null) {
                throw new IllegalArgumentException("未知折扣类型: " + type);
            }
            return policy.discount(original);
        }
    }

    public static void main(String[] args) {
        DiscountCalculator calculator = new DiscountCalculator(
                List.of(new VipDiscount(), new NoDiscount()));
        int result = calculator.calculate("VIP", 100);
        if (result != 90) {
            throw new IllegalStateException("策略计算结果不符合预期: " + result);
        }
        System.out.println("策略模式实验通过: " + result);
    }
}
