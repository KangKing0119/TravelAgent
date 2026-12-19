package com.travelplanner.api;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.core.task.TaskRejectedException;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;
import org.springframework.stereotype.Service;

import static com.travelplanner.api.TravelModels.*;

@Service
class JobRunner {

    private static final Logger LOG = LoggerFactory.getLogger(JobRunner.class);

    private final TripStore store;
    private final AgentClient agent;
    private final ThreadPoolTaskExecutor executor;

    JobRunner(TripStore store, AgentClient agent, ThreadPoolTaskExecutor plannerExecutor) {
        this.store = store;
        this.agent = agent;
        this.executor = plannerExecutor;
    }

    JobReceipt submit(PendingJob job) {
        try {
            executor.execute(() -> run(job));
        } catch (TaskRejectedException busy) {
            store.fail(job.id(), "规划任务较多，请稍后重试");
        }
        return new JobReceipt(job.tripId(), job.id());
    }

    @EventListener(ApplicationReadyEvent.class)
    void restore() {
        store.resumePending().forEach(this::submit);
    }

    private void run(PendingJob job) {
        // 启动时恢复的任务可能刚被提交过，先到数据库认领。
        if (!store.claim(job.id())) {
            return;
        }

        try {
            AgentResult result = agent.plan(job.request(), (stage, message) ->
                    store.progress(job.id(), limit(stage, 80), limit(message, 1000)));
            store.complete(job, result);
        } catch (AgentClient.AgentException failure) {
            store.fail(job.id(), limit(failure.getMessage(), 1000));
        } catch (RuntimeException failure) {
            LOG.warn("Planning job {} failed", job.id(), failure);
            store.fail(job.id(), "规划服务暂时不可用，请稍后重试");
        }
    }

    private String limit(String value, int length) {
        return value.length() > length ? value.substring(0, length) : value;
    }
}
