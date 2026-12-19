package com.travelplanner.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.LocalDate;
import java.util.Optional;
import java.util.function.BiConsumer;

import static com.travelplanner.api.TravelModels.*;

@Component
class AgentClient {

    private final RestClient client;
    private final ObjectMapper json;

    AgentClient(RestClient.Builder builder, ObjectMapper json, @Value("${travel.agent-url}") String url) {
        var requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(Duration.ofSeconds(5));
        requestFactory.setReadTimeout(Duration.ofSeconds(90));
        this.client = builder.baseUrl(url).requestFactory(requestFactory).build();
        this.json = json;
    }

    JsonNode destinations() {
        return client.get().uri("/destinations").retrieve().body(JsonNode.class);
    }

    JsonNode destinationContext(String destination, LocalDate startDate, int days) {
        return client.get()
                .uri(uri -> uri.path("/destinations/{destination}/context")
                        .queryParam("days", days)
                        .queryParamIfPresent("startDate", Optional.ofNullable(startDate))
                        .build(destination))
                .retrieve()
                .body(JsonNode.class);
    }

    AgentResult plan(AgentRequest request, BiConsumer<String, String> progress) {
        return client.post()
                .uri("/plan/stream")
                .contentType(MediaType.APPLICATION_JSON)
                .accept(MediaType.APPLICATION_NDJSON)
                .body(request)
                .exchange((httpRequest, response) -> {
                    if (response.getStatusCode().isError()) {
                        throw new AgentException("规划服务暂时无法响应，请稍后重试");
                    }
                    return readPlan(response.getBody(), progress);
                });
    }

    private AgentResult readPlan(InputStream body, BiConsumer<String, String> progress) throws IOException {
        try (var stream = new BufferedReader(new InputStreamReader(body, StandardCharsets.UTF_8))) {
            String line;
            while ((line = stream.readLine()) != null) {
                if (line.isBlank()) {
                    continue;
                }

                JsonNode event = json.readTree(line);
                switch (event.path("type").asText()) {
                    case "progress" -> progress.accept(
                            event.path("stage").asText("reading"),
                            event.path("message").asText("正在规划行程"));
                    case "result" -> {
                        JsonNode plan = event.path("plan");
                        if (!plan.isObject() || !plan.path("days").isArray() || plan.path("days").isEmpty()) {
                            throw new AgentException("规划服务返回的行程不完整，请重试");
                        }
                        JsonNode requirements = event.path("requirements");
                        return new AgentResult(plan, requirements.isObject() ? requirements : null);
                    }
                    case "error" -> throw new AgentException(event.path("message").asText("行程生成失败，请重试"));
                    default -> { }
                }
            }
        }
        // HTTP 200 只表示流已建立，收到 result 才算规划成功。
        throw new AgentException("规划连接提前结束，请重试");
    }

    static class AgentException extends RuntimeException {
        AgentException(String message) {
            super(message);
        }
    }
}
