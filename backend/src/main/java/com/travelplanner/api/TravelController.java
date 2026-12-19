package com.travelplanner.api;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.validation.Valid;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

import static com.travelplanner.api.TravelModels.*;

@RestController
@RequestMapping("/api")
class TravelController {

    private final TripStore store;
    private final JobRunner jobs;
    private final AgentClient agent;
    private final PdfExporter pdf;

    TravelController(TripStore store, JobRunner jobs, AgentClient agent, PdfExporter pdf) {
        this.store = store;
        this.jobs = jobs;
        this.agent = agent;
        this.pdf = pdf;
    }

    @GetMapping("/health")
    Status health() {
        return new Status("ok");
    }

    @GetMapping("/destinations")
    JsonNode destinations() {
        try {
            return agent.destinations();
        } catch (RestClientException unavailable) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "暂时无法加载目的地，请稍后重试");
        }
    }

    @GetMapping("/destinations/{destination}/context")
    JsonNode destinationContext(
            @PathVariable String destination,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate startDate,
            @RequestParam(defaultValue = "3") int days) {
        var city = destination.strip();
        if (city.isEmpty() || city.length() > 60 || days < 1 || days > 14) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "请选择目的地和 1 至 14 天的行程");
        }
        try {
            return agent.destinationContext(city, startDate, days);
        } catch (HttpClientErrorException.NotFound unknownCity) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "暂未查到该城市的景点资料，请核对城市名或稍后重试");
        } catch (RestClientException unavailable) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "暂时无法加载目的地信息，请稍后重试");
        }
    }

    @PostMapping("/plans")
    @ResponseStatus(HttpStatus.ACCEPTED)
    JobReceipt create(@Valid @RequestBody Requirements body) {
        var normalized = new Requirements(
                body.destination().strip(),
                body.days(),
                body.travelers(),
                body.budget(),
                body.startDate(),
                body.preferences() == null
                        ? List.of()
                        : body.preferences().stream().map(String::strip).distinct().toList());
        return jobs.submit(store.create(normalized));
    }

    @PostMapping("/plans/{tripId}/revisions")
    @ResponseStatus(HttpStatus.ACCEPTED)
    JobReceipt revise(@PathVariable String tripId, @Valid @RequestBody Revision body) {
        return jobs.submit(store.revise(tripId, body));
    }

    @GetMapping("/jobs/{jobId}")
    Job job(@PathVariable String jobId) {
        return store.job(jobId);
    }

    @GetMapping(value = "/jobs/{jobId}/events", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    SseEmitter progress(@PathVariable String jobId) {
        Job initial = store.job(jobId);
        var emitter = new SseEmitter(180_000L);
        var closed = new AtomicBoolean();
        emitter.onCompletion(() -> closed.set(true));
        emitter.onError(error -> closed.set(true));
        emitter.onTimeout(() -> {
            closed.set(true);
            emitter.complete();
        });
        Thread.ofVirtual()
                .name("travel-progress-" + jobId)
                .start(() -> stream(jobId, initial, emitter, closed));
        return emitter;
    }

    @GetMapping("/plans")
    SavedPlans saved() {
        return new SavedPlans(store.savedPlans());
    }

    @GetMapping("/plans/{tripId}")
    Snapshot plan(@PathVariable String tripId, @RequestParam(required = false) Integer version) {
        return store.snapshot(tripId, version);
    }

    @GetMapping("/plans/{tripId}/versions")
    Versions versions(@PathVariable String tripId) {
        return new Versions(store.versions(tripId).stream()
                .map(plan -> new VersionSummary(plan.version(), plan.saved(), plan.plan().path("title").asText()))
                .toList());
    }

    @PostMapping("/plans/{tripId}/save")
    Snapshot save(@PathVariable String tripId, @Valid @RequestBody Save body) {
        return store.save(tripId, body.version());
    }

    @GetMapping(value = "/plans/{tripId}/export", produces = MediaType.APPLICATION_PDF_VALUE)
    ResponseEntity<byte[]> export(
            @PathVariable String tripId,
            @RequestParam(required = false) Integer version) throws IOException {
        Snapshot snapshot = store.snapshot(tripId, version);
        String filename = snapshot.plan().path("destination").asText("旅行") + "行程-v" + snapshot.version() + ".pdf";
        return ResponseEntity.ok()
                .contentType(MediaType.APPLICATION_PDF)
                .headers(headers -> headers.setContentDisposition(
                        ContentDisposition.attachment().filename(filename, StandardCharsets.UTF_8).build()))
                .body(pdf.export(snapshot));
    }

    private void stream(String jobId, Job initial, SseEmitter emitter, AtomicBoolean closed) {
        Job current = initial;
        Job previous = null;
        int idleTicks = 0;
        try {
            while (!closed.get()) {
                if (!current.equals(previous)) {
                    emitter.send(SseEmitter.event().data(current, MediaType.APPLICATION_JSON));
                    previous = current;
                    idleTicks = 0;
                } else if (++idleTicks >= 40) {
                    // 进度约 12 秒没变时发 SSE 注释保活，避免触发前端的 onmessage。
                    emitter.send(SseEmitter.event().comment("keepalive"));
                    idleTicks = 0;
                }
                if (current.finished()) {
                    emitter.complete();
                    return;
                }
                Thread.sleep(300);
                current = store.job(jobId);
            }
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            emitter.complete();
        } catch (IOException | IllegalStateException disconnected) {
            emitter.complete();
        }
    }

    record Status(String status) {}
    record SavedPlans(List<SavedPlan> plans) {}
    record VersionSummary(int version, boolean saved, String title) {}
    record Versions(List<VersionSummary> versions) {}
}
