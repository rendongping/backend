package manual.labs;

import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.stream.IntStream;

public final class VirtualThreadDemo {
    private VirtualThreadDemo() {
    }

    public static void main(String[] args) throws Exception {
        List<Callable<Integer>> tasks = IntStream.range(0, 5)
                .mapToObj(i -> (Callable<Integer>) () -> {
                    Thread.sleep(50);
                    return i * i;
                })
                .toList();

        try (ExecutorService executor = Executors.newVirtualThreadPerTaskExecutor()) {
            List<Future<Integer>> results = executor.invokeAll(tasks);
            for (int i = 0; i < results.size(); i++) {
                int actual = results.get(i).get();
                if (actual != i * i) {
                    throw new IllegalStateException("虚拟线程任务结果不符合预期: " + actual);
                }
                System.out.println(actual);
            }
        }
        System.out.println("JDK 21 虚拟线程实验通过");
    }
}
