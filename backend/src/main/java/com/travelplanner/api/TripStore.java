package com.travelplanner.api;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.UUID;

import static com.travelplanner.api.TravelModels.*;

@Repository
class TripStore {

    private final JdbcClient jdbc;
    private final ObjectMapper json;

    TripStore(JdbcClient jdbc, ObjectMapper json) {
        this.jdbc = jdbc;
        this.json = json;
    }

    @Transactional
    public PendingJob create(Requirements requirements) {
        String tripId = UUID.randomUUID().toString();
        jdbc.sql("INSERT INTO travel_trips (id) VALUES (?)").param(tripId).update();
        return queue(tripId, new AgentRequest(tripId, json.valueToTree(requirements), null, null));
    }

    @Transactional
    public PendingJob revise(String tripId, Revision revision) {
        // 锁住行程再查任务，防止并发改程重复入队。
        int currentVersion = version(tripId, true);
        int active = jdbc.sql("""
                SELECT COUNT(*) FROM travel_jobs WHERE trip_id = ? AND job_status IN ('queued', 'running')
                """).param(tripId).query(Integer.class).single();
        if (active > 0) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该行程正在生成，请等待本次任务完成");
        }

        Snapshot base = snapshot(tripId, revision.baseVersion() == null ? currentVersion : revision.baseVersion());
        return queue(tripId, new AgentRequest(
                tripId, base.requirements(), base.plan(), revision.message().strip()));
    }

    @Transactional
    public List<PendingJob> resumePending() {
        jdbc.sql("""
                UPDATE travel_jobs SET job_status = 'queued', stage = 'queued', message = '正在恢复规划任务'
                WHERE job_status = 'running'
                """).update();
        return jdbc.sql("""
                SELECT id, trip_id, request_json FROM travel_jobs WHERE job_status = 'queued' ORDER BY created_at
                """)
                .query((row, index) -> new PendingJob(
                        row.getString("id"),
                        row.getString("trip_id"),
                        read(row.getString("request_json"), AgentRequest.class)))
                .list();
    }

    boolean claim(String jobId) {
        return jdbc.sql("""
                UPDATE travel_jobs SET job_status = 'running', stage = 'reading', message = '正在理解出行条件'
                WHERE id = ? AND job_status = 'queued'
                """).param(jobId).update() == 1;
    }

    void progress(String jobId, String stage, String message) {
        jdbc.sql("UPDATE travel_jobs SET stage = ?, message = ? WHERE id = ? AND job_status = 'running'")
                .params(stage, message, jobId).update();
    }

    @Transactional
    public void complete(PendingJob job, AgentResult result) {
        // 即使基于旧版改程，新版本号也从当前最高版本往后排。
        int updatedVersion = version(job.tripId(), true) + 1;
        JsonNode requirements = result.requirements() == null
                ? job.request().requirements()
                : result.requirements();

        jdbc.sql("""
                INSERT INTO travel_versions (trip_id, version, requirements_json, plan_json) VALUES (?, ?, ?, ?)
                """).params(job.tripId(), updatedVersion, write(requirements), write(result.plan())).update();
        jdbc.sql("UPDATE travel_trips SET current_version = ? WHERE id = ?")
                .params(updatedVersion, job.tripId()).update();

        int finished = jdbc.sql("""
                UPDATE travel_jobs SET job_status = 'succeeded', stage = 'done', message = '行程已生成', result_version = ?
                WHERE id = ? AND job_status = 'running'
                """).params(updatedVersion, job.id()).update();
        if (finished != 1) {
            throw new IllegalStateException("Planning job is no longer running");
        }
    }

    void fail(String jobId, String message) {
        jdbc.sql("""
                UPDATE travel_jobs SET job_status = 'failed', stage = 'failed', message = ?
                WHERE id = ? AND job_status IN ('queued', 'running')
                """).params(message, jobId).update();
    }

    Job job(String jobId) {
        return jdbc.sql("""
                SELECT job_status, stage, message, trip_id, result_version FROM travel_jobs WHERE id = ?
                """)
                .param(jobId)
                .query((row, index) -> new Job(
                        row.getString("job_status"),
                        row.getString("stage"),
                        row.getString("message"),
                        row.getString("trip_id"),
                        row.getObject("result_version", Integer.class)))
                .optional()
                .orElseThrow(() -> missing("规划任务不存在"));
    }

    Snapshot snapshot(String tripId, Integer requestedVersion) {
        int selectedVersion = requestedVersion == null ? version(tripId, false) : requestedVersion;
        return jdbc.sql("SELECT * FROM travel_versions WHERE trip_id = ? AND version = ?")
                .params(tripId, selectedVersion)
                .query((row, index) -> snapshot(row))
                .optional()
                .orElseThrow(() -> missing("该行程版本尚未生成或不存在"));
    }

    @Transactional
    public Snapshot save(String tripId, int version) {
        snapshot(tripId, version);
        jdbc.sql("UPDATE travel_versions SET saved_at = ? WHERE trip_id = ? AND version = ? AND saved_at IS NULL")
                .params(OffsetDateTime.now(ZoneOffset.UTC), tripId, version).update();
        return snapshot(tripId, version);
    }

    List<SavedPlan> savedPlans() {
        // 「我的行程」只展示已保存的最高版本，补存旧版不影响排序。
        return jdbc.sql("""
                SELECT v.* FROM travel_versions v
                JOIN (SELECT trip_id, MAX(version) AS version FROM travel_versions
                      WHERE saved_at IS NOT NULL GROUP BY trip_id) latest
                  ON v.trip_id = latest.trip_id AND v.version = latest.version
                ORDER BY v.saved_at DESC
                """).query((row, index) -> {
            Snapshot stored = snapshot(row);
            return new SavedPlan(
                    stored.tripId(),
                    stored.version(),
                    stored.plan().path("destination").asText(),
                    stored.plan().path("days").size(),
                    row.getObject("saved_at", OffsetDateTime.class),
                    stored.plan().path("totalCost").asInt());
        }).list();
    }

    List<Snapshot> versions(String tripId) {
        version(tripId, false);
        return jdbc.sql("SELECT * FROM travel_versions WHERE trip_id = ? ORDER BY version DESC")
                .param(tripId)
                .query((row, index) -> snapshot(row))
                .list();
    }

    private Snapshot snapshot(ResultSet row) throws SQLException {
        return new Snapshot(
                row.getString("trip_id"),
                row.getInt("version"),
                row.getObject("saved_at") != null,
                read(row.getString("requirements_json"), JsonNode.class),
                read(row.getString("plan_json"), JsonNode.class));
    }

    private int version(String tripId, boolean lock) {
        String query = "SELECT current_version FROM travel_trips WHERE id = ?";
        return jdbc.sql(lock ? query + " FOR UPDATE" : query)
                .param(tripId)
                .query(Integer.class)
                .optional()
                .orElseThrow(() -> missing("行程不存在"));
    }

    private PendingJob queue(String tripId, AgentRequest request) {
        String jobId = UUID.randomUUID().toString();
        jdbc.sql("""
                INSERT INTO travel_jobs (id, trip_id, job_status, stage, message, request_json, created_at)
                VALUES (?, ?, 'queued', 'queued', '正在等待规划', ?, ?)
                """).params(jobId, tripId, write(request), OffsetDateTime.now(ZoneOffset.UTC)).update();
        return new PendingJob(jobId, tripId, request);
    }

    private ResponseStatusException missing(String message) {
        return new ResponseStatusException(HttpStatus.NOT_FOUND, message);
    }

    private String write(Object value) {
        try {
            return json.writeValueAsString(value);
        } catch (JsonProcessingException failure) {
            throw new IllegalStateException("Could not serialize planning data", failure);
        }
    }

    private <T> T read(String value, Class<T> type) {
        try {
            return json.readValue(value, type);
        } catch (JsonProcessingException failure) {
            throw new IllegalStateException("Could not read stored planning data", failure);
        }
    }
}
