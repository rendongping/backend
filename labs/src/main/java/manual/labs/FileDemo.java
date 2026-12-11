package manual.labs;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.List;

public final class FileDemo {
    private FileDemo() {
    }

    public static void main(String[] args) throws IOException {
        Path path = Path.of("target", "demo.txt");
        Files.createDirectories(path.getParent());
        Files.writeString(
                path,
                "第一行\n第二行\n",
                StandardCharsets.UTF_8,
                StandardOpenOption.CREATE,
                StandardOpenOption.TRUNCATE_EXISTING,
                StandardOpenOption.WRITE);

        List<String> lines = Files.readAllLines(path, StandardCharsets.UTF_8);
        if (!List.of("第一行", "第二行").equals(lines)) {
            throw new IllegalStateException("文件读写结果不符合预期: " + lines);
        }
        System.out.println("文件实验通过: " + path.toAbsolutePath());
    }
}
