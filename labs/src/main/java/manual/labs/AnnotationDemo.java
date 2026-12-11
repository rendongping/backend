package manual.labs;

import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;
import java.lang.reflect.Method;

public final class AnnotationDemo {
    private AnnotationDemo() {
    }

    @Retention(RetentionPolicy.RUNTIME)
    @Target(ElementType.METHOD)
    @interface Audit {
        String value();
    }

    static final class ReportService {
        @Audit("生成日报")
        void daily() {
            System.out.println("daily report");
        }
    }

    public static void main(String[] args) throws Exception {
        Method method = ReportService.class.getDeclaredMethod("daily");
        Audit audit = method.getAnnotation(Audit.class);
        if (audit == null || !"生成日报".equals(audit.value())) {
            throw new IllegalStateException("未读取到预期注解");
        }
        System.out.println(method.getName() + " -> " + audit.value());
        method.invoke(new ReportService());
    }
}
