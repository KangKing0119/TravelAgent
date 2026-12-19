CREATE TABLE IF NOT EXISTS travel_trips (
    id VARCHAR(36) PRIMARY KEY,
    current_version INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS travel_versions (
    trip_id VARCHAR(36) NOT NULL REFERENCES travel_trips(id),
    version INTEGER NOT NULL,
    requirements_json TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    saved_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (trip_id, version)
);

CREATE TABLE IF NOT EXISTS travel_jobs (
    id VARCHAR(36) PRIMARY KEY,
    trip_id VARCHAR(36) NOT NULL REFERENCES travel_trips(id),
    job_status VARCHAR(12) NOT NULL,
    stage VARCHAR(80) NOT NULL,
    message VARCHAR(1000),
    request_json TEXT NOT NULL,
    result_version INTEGER,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE INDEX IF NOT EXISTS travel_jobs_trip_status ON travel_jobs (trip_id, job_status);
