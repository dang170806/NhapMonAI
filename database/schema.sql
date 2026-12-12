-- Application schema. The same schema is managed with SQLAlchemy metadata
-- by `python -m backend.app.database.init_db`.
CREATE TABLE IF NOT EXISTS stations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    zone VARCHAR(200),
    source_dataset VARCHAR(40) NOT NULL DEFAULT 'hk',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_stations_name_source UNIQUE (name, source_dataset)
);
CREATE INDEX IF NOT EXISTS ix_stations_name ON stations(name);

CREATE TABLE IF NOT EXISTS model_versions (
    id SERIAL PRIMARY KEY,
    model_key VARCHAR(120) NOT NULL UNIQUE,
    task VARCHAR(60) NOT NULL,
    species VARCHAR(40) NOT NULL,
    version VARCHAR(40) NOT NULL,
    artifact_path TEXT NOT NULL,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    provenance TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_model_versions_model_key ON model_versions(model_key);

CREATE TABLE IF NOT EXISTS sensor_records (
    id SERIAL PRIMARY KEY,
    station_id INTEGER REFERENCES stations(id) ON DELETE SET NULL,
    species VARCHAR(40) NOT NULL,
    measured_at TIMESTAMPTZ NOT NULL,
    "values" JSONB NOT NULL,
    request_fingerprint VARCHAR(64) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_sensor_records_station_measured_at ON sensor_records(station_id, measured_at);

CREATE TABLE IF NOT EXISTS imputed_records (
    id SERIAL PRIMARY KEY,
    sensor_record_id INTEGER NOT NULL REFERENCES sensor_records(id) ON DELETE CASCADE,
    target VARCHAR(200) NOT NULL,
    predicted_value DOUBLE PRECISION NOT NULL,
    provenance VARCHAR(20) NOT NULL DEFAULT 'ai',
    model_version_id INTEGER REFERENCES model_versions(id),
    model_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_imputed_sensor_target ON imputed_records(sensor_record_id, target);

CREATE TABLE IF NOT EXISTS classification_results (
    id SERIAL PRIMARY KEY,
    sensor_record_id INTEGER NOT NULL REFERENCES sensor_records(id) ON DELETE CASCADE,
    species VARCHAR(40) NOT NULL,
    predicted_label VARCHAR(120) NOT NULL,
    probabilities JSONB NOT NULL,
    model_version_id INTEGER REFERENCES model_versions(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_classification_species_created ON classification_results(species, created_at);

CREATE TABLE IF NOT EXISTS forecast_results (
    id SERIAL PRIMARY KEY,
    station_id INTEGER NOT NULL REFERENCES stations(id) ON DELETE CASCADE,
    feature VARCHAR(200) NOT NULL,
    target_month VARCHAR(7) NOT NULL,
    horizon_months INTEGER NOT NULL,
    predicted_value DOUBLE PRECISION NOT NULL,
    method VARCHAR(40) NOT NULL,
    model_version_id INTEGER REFERENCES model_versions(id),
    source_last_observed_month VARCHAR(7) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_forecast_station_month ON forecast_results(station_id, target_month);
