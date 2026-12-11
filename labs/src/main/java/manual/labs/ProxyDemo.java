package manual.labs;

import java.lang.reflect.Proxy;

public final class ProxyDemo {
    private ProxyDemo() {
    }

    interface Greeter {
        String greet(String name);
    }

    static final class DefaultGreeter implements Greeter {
        @Override
        public String greet(String name) {
            return "hello " + name;
        }
    }

    public static void main(String[] args) {
        Greeter target = new DefaultGreeter();
        Greeter proxy = (Greeter) Proxy.newProxyInstance(
                Greeter.class.getClassLoader(),
                new Class<?>[]{Greeter.class},
                (ignored, method, methodArgs) -> {
                    long start = System.nanoTime();
                    try {
                        return method.invoke(target, methodArgs);
                    } finally {
                        System.out.println(method.getName() + " 耗时(ns): "
                                + (System.nanoTime() - start));
                    }
                });

        String result = proxy.greet("Ada");
        if (!"hello Ada".equals(result)) {
            throw new IllegalStateException("代理调用结果不符合预期: " + result);
        }
        System.out.println("动态代理实验通过: " + result);
    }
}
