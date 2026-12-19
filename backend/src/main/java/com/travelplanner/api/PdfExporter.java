package com.travelplanner.api;

import com.fasterxml.jackson.databind.JsonNode;
import org.apache.fontbox.ttf.TrueTypeCollection;
import org.apache.fontbox.ttf.TrueTypeFont;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.PDPageContentStream;
import org.apache.pdfbox.pdmodel.common.PDRectangle;
import org.apache.pdfbox.pdmodel.font.PDType0Font;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ResponseStatusException;

import java.awt.Color;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

import static com.travelplanner.api.TravelModels.Snapshot;

@Component
class PdfExporter {

    private static final Color INK = new Color(34, 56, 49);
    private static final Color ACCENT = new Color(56, 105, 86);
    private static final Color MUTED = new Color(89, 105, 99);
    private static final Color RULE = new Color(223, 229, 222);
    private static final float MARGIN = 48;
    private static final PDRectangle SIZE = PDRectangle.A4;
    private static final Pattern YUAN_AMOUNT = Pattern.compile("[¥￥]\\h*(\\d+(?:[.,]\\d+)*)");

    private final String fontOverride;

    PdfExporter(@Value("${travel.pdf-font}") String fontOverride) {
        this.fontOverride = fontOverride;
    }

    byte[] export(Snapshot snapshot) throws IOException {
        Path path = fontPath();
        boolean collection = path.getFileName().toString().toLowerCase(Locale.ROOT).endsWith(".ttc");
        try (var fonts = collection ? new TrueTypeCollection(path.toFile()) : null;
             var document = new PDDocument()) {
            PDType0Font font = fonts == null
                    ? PDType0Font.load(document, path.toFile())
                    : loadCollectionFont(document, fonts);
            document.getDocumentInformation().setTitle(snapshot.plan().path("title").asText("旅行行程"));
            try (var page = new Pages(document, font, snapshot.version())) {
                render(page, snapshot);
            }
            var output = new ByteArrayOutputStream();
            document.save(output);
            return output.toByteArray();
        }
    }

    private PDType0Font loadCollectionFont(PDDocument document, TrueTypeCollection collection) throws IOException {
        var fonts = new ArrayList<TrueTypeFont>();
        collection.processAllFonts(fonts::add);
        if (fonts.isEmpty()) {
            throw new IOException("No TrueType font could be read from the collection");
        }
        return PDType0Font.load(document, fonts.getFirst(), true);
    }

    private Path fontPath() {
        if (!fontOverride.isBlank()) {
            Path configured = Path.of(fontOverride);
            if (Files.isRegularFile(configured)) {
                return configured;
            }
        } else {
            String windows = System.getenv().getOrDefault("WINDIR", "C:/Windows");
            for (String candidate : List.of(
                    windows + "/Fonts/simhei.ttf",
                    windows + "/Fonts/simsun.ttc",
                    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                    "/usr/share/fonts/truetype/arphic/uming.ttc",
                    "/System/Library/Fonts/PingFang.ttc")) {
                Path path = Path.of(candidate);
                if (Files.isRegularFile(path)) {
                    return path;
                }
            }
        }
        throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
                "缺少中文 PDF 字体，请通过 TRAVEL_PDF_FONT 指定可读取的 TTF 或 TTC 字体文件");
    }

    private void render(Pages page, Snapshot snapshot) throws IOException {
        JsonNode plan = snapshot.plan();
        JsonNode requirements = snapshot.requirements();
        String currency = plan.path("currency").asText("CNY");
        page.text("旅行行程  /  版本 " + snapshot.version(), 10, ACCENT);
        page.gap(12);
        page.text(plan.path("title").asText(plan.path("destination").asText("旅行行程")), 25, INK);
        page.gap(8);
        page.text(plan.path("destination").asText() + "  ·  "
                + plan.path("days").size() + " 天  ·  "
                + requirements.path("travelers").asInt(1) + " 人  ·  预计总额 "
                + amount(plan.path("totalCost"), currency), 11, ACCENT);
        page.text(plan.path("summary").asText(), 11, INK);

        for (JsonNode day : plan.path("days")) {
            page.section("第 " + day.path("day").asText() + " 天  " + day.path("title").asText());
            page.text(day.path("area").asText() + "  ·  预计小计 " + amount(day.path("subtotal"), currency), 10, MUTED);
            for (JsonNode item : day.path("items")) {
                var details = new ArrayList<String>();
                add(details, item.path("location").asText());
                if (item.path("durationMinutes").isNumber()) {
                    details.add(item.path("durationMinutes").asText() + " 分钟");
                }
                if (item.path("cost").isNumber()) {
                    details.add(amount(item.path("cost"), currency));
                }
                add(details, sources(item.path("sourceIds")));
                page.activity(
                        item.path("time").asText() + "  " + item.path("title").asText(),
                        String.join("  ·  ", details),
                        item.path("description").asText());
            }
        }

        if (!plan.path("warnings").isEmpty()) {
            page.section("出行前确认");
            for (JsonNode warning : plan.path("warnings")) {
                page.text("-  " + warning.asText(), 10, INK);
            }
        }
        if (!plan.path("sources").isEmpty()) {
            page.section("攻略来源");
            for (JsonNode source : plan.path("sources")) {
                page.text(source.path("id").asText() + "  " + source.path("title").asText()
                        + "  " + source.path("updatedAt").asText(), 10, INK);
                page.text(source.path("url").asText(), 9, MUTED);
            }
        }
    }

    private static void add(List<String> details, String value) {
        if (!value.isBlank()) {
            details.add(value);
        }
    }

    private static String sources(JsonNode ids) {
        var labels = new ArrayList<String>();
        ids.forEach(id -> add(labels, id.asText()));
        return labels.isEmpty() ? "" : "来源 " + String.join("、", labels);
    }

    private static String amount(JsonNode value, String currency) {
        if (!value.isNumber()) {
            return "待确认";
        }
        return "CNY".equals(currency) ? value.asText() + " 元" : currency + " " + value.asText();
    }

    private static final class Pages implements AutoCloseable {

        private final PDDocument document;
        private final PDType0Font font;
        private final int version;
        private PDPageContentStream content;
        private float y;

        private Pages(PDDocument document, PDType0Font font, int version) throws IOException {
            this.document = document;
            this.font = font;
            this.version = version;
            newPage();
        }

        private void section(String heading) throws IOException {
            if (y < MARGIN + 90) {
                newPage();
            }
            gap(14);
            content.setStrokingColor(RULE);
            content.moveTo(MARGIN, y);
            content.lineTo(SIZE.getWidth() - MARGIN, y);
            content.stroke();
            gap(24);
            text(heading, 15, ACCENT);
        }

        private void gap(float points) {
            y -= points;
        }

        private void text(String value, float size, Color color) throws IOException {
            writeLines(wrap(value, size), size, color);
        }

        private void activity(String heading, String details, String description) throws IOException {
            var headingLines = wrap(heading, 11);
            var detailLines = wrap(details, 9);
            var descriptionLines = wrap(description, 10);

            // 尽量把活动放在同一页。整页都放不下时，给标题和后续首行留出空间。
            float height = 6 + headingLines.size() * 17 + detailLines.size() * 15 + descriptionLines.size() * 16;
            float availableOnNewPage = SIZE.getHeight() - 2 * MARGIN - 16;
            float minimum = 6 + headingLines.size() * 17
                    + (detailLines.isEmpty() ? 0 : 15)
                    + (descriptionLines.isEmpty() ? 0 : 16);
            float required = height <= availableOnNewPage ? height : Math.min(minimum, availableOnNewPage);
            if (y - required < MARGIN + 16) {
                newPage();
            }

            gap(6);
            writeLines(headingLines, 11, INK);
            writeLines(detailLines, 9, MUTED);
            writeLines(descriptionLines, 10, INK);
        }

        private List<String> wrap(String value, float size) throws IOException {
            var lines = new ArrayList<String>();
            // 部分中文字体缺少货币符号，折行前统一换成文字。
            String normalized = YUAN_AMOUNT.matcher(value)
                    .replaceAll("$1 元")
                    .replace("¥", "人民币 ")
                    .replace("￥", "人民币 ");
            float maxWidth = SIZE.getWidth() - 2 * MARGIN;
            for (String paragraph : normalized.split("\\R")) {
                StringBuilder line = new StringBuilder();
                float width = 0;
                for (int offset = 0; offset < paragraph.length();) {
                    int codePoint = paragraph.codePointAt(offset);
                    offset += Character.charCount(codePoint);
                    String character = Character.isWhitespace(codePoint) ? " " : Character.toString(codePoint);
                    float characterWidth;
                    try {
                        characterWidth = font.getStringWidth(character) * size / 1000;
                    } catch (IllegalArgumentException unsupportedGlyph) {
                        character = "?";
                        characterWidth = font.getStringWidth(character) * size / 1000;
                    }
                    if (width + characterWidth > maxWidth) {
                        lines.add(line.toString().stripTrailing());
                        line.setLength(0);
                        width = 0;
                    }
                    line.append(character);
                    width += characterWidth;
                }
                if (!line.isEmpty()) {
                    lines.add(line.toString().stripTrailing());
                }
            }
            return lines;
        }

        private void writeLines(List<String> lines, float size, Color color) throws IOException {
            for (String line : lines) {
                line(line, size, color);
            }
        }

        private void line(String text, float size, Color color) throws IOException {
            if (y < MARGIN + 16) {
                newPage();
            }
            write(text, size, color, MARGIN, y);
            y -= size + 6;
        }

        private void write(String text, float size, Color color, float x, float baseline) throws IOException {
            content.beginText();
            content.setFont(font, size);
            content.setNonStrokingColor(color);
            content.newLineAtOffset(x, baseline);
            content.showText(text);
            content.endText();
        }

        private void newPage() throws IOException {
            if (content != null) {
                close();
            }
            var page = new PDPage(SIZE);
            document.addPage(page);
            content = new PDPageContentStream(document, page);
            y = SIZE.getHeight() - MARGIN;
        }

        @Override
        public void close() throws IOException {
            try {
                write("旅行行程  /  版本 " + version + "  /  第 " + document.getNumberOfPages() + " 页", 9, MUTED, MARGIN, 32);
            } finally {
                content.close();
            }
        }
    }
}
