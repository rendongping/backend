package manual.labs;

public final class TemplateDemo {
    private TemplateDemo() {
    }

    abstract static class ReportExporter {
        public final String export() {
            String data = loadData();
            String formatted = format(data);
            return writeHeader() + formatted;
        }

        protected abstract String loadData();

        protected abstract String format(String data);

        protected String writeHeader() {
            return "REPORT\n";
        }
    }

    static final class CsvReportExporter extends ReportExporter {
        @Override
        protected String loadData() {
            return "Ada,100";
        }

        @Override
        protected String format(String data) {
            return data + "\n";
        }
    }

    public static void main(String[] args) {
        String result = new CsvReportExporter().export();
        if (!"REPORT\nAda,100\n".equals(result)) {
            throw new IllegalStateException("模板方法结果不符合预期: " + result);
        }
        System.out.print(result);
        System.out.println("模板方法实验通过");
    }
}
