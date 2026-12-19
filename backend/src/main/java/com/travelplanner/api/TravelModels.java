package com.travelplanner.api;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

final class TravelModels {

    private TravelModels() {}

    record Requirements(
            @NotBlank(message = "请输入目的地") @Size(max = 60) String destination,
            @NotNull
            @Min(value = 1, message = "至少规划 1 天")
            @Max(value = 14, message = "最多规划 14 天")
            Integer days,
            @NotNull @Min(1) @Max(16) Integer travelers,
            @NotNull @Min(0) @Max(1_000_000) Integer budget,
            LocalDate startDate,
            @Size(max = 20) List<@NotBlank @Size(max = 80) String> preferences) {}

    record Revision(
            @NotBlank(message = "请输入修改要求") @Size(max = 1000) String message,
            @Min(1) Integer baseVersion) {}

    record Save(@NotNull @Min(1) Integer version) {}

    record JobReceipt(String tripId, String jobId) {}

    record Job(String status, String stage, String message, String tripId, Integer version) {
        boolean finished() {
            return "succeeded".equals(status) || "failed".equals(status);
        }
    }

    record PendingJob(String id, String tripId, AgentRequest request) {}

    record AgentRequest(String threadId, JsonNode requirements, JsonNode previousPlan, String message) {}

    record AgentResult(JsonNode plan, JsonNode requirements) {}

    record Snapshot(String tripId, int version, boolean saved, JsonNode requirements, JsonNode plan) {}

    record SavedPlan(
            String tripId,
            int version,
            String destination,
            int days,
            OffsetDateTime updatedAt,
            int totalCost) {}
}
