-- Urban Green Intelligence | MySQL 8.0.16+ (InnoDB, utf8mb4)
-- Run in MySQL Workbench, or:  mysql -u root -p < database/schema_mysql.sql
-- Safe to re-run. Zone shapes are plain GeoJSON (lon/lat) + bounding box + centroid: no spatial types needed.
-- ENUM tip: compare risk levels by position, e.g. FIELD(risk,'Low','Medium','High','Very High') >= 3, not risk >= 'High'.
CREATE DATABASE IF NOT EXISTS urban_green CHARACTER SET utf8mb4;
USE urban_green;

CREATE TABLE IF NOT EXISTS cities (
  city_id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(120) NOT NULL, state VARCHAR(120), country VARCHAR(80) NOT NULL DEFAULT 'India',
  min_lon DOUBLE, min_lat DOUBLE, max_lon DOUBLE, max_lat DOUBLE, lon DOUBLE, lat DOUBLE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE KEY uq_city (name, state)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS zones (
  zone_id BIGINT AUTO_INCREMENT PRIMARY KEY, city_id INT NOT NULL, zone_code VARCHAR(40) NOT NULL, ward_name VARCHAR(120),
  geometry_json JSON NOT NULL,                                  -- GeoJSON Polygon/MultiPolygon, EPSG:4326, lon/lat order
  min_lon DOUBLE NOT NULL, min_lat DOUBLE NOT NULL, max_lon DOUBLE NOT NULL, max_lat DOUBLE NOT NULL,   -- bounding box
  lon DOUBLE NOT NULL, lat DOUBLE NOT NULL,                     -- centroid
  area_km2 DOUBLE, elevation_m FLOAT, slope_deg FLOAT,
  UNIQUE KEY uq_zone (city_id, zone_code), KEY ix_zone_bbox (city_id, min_lon, max_lon, min_lat, max_lat),
  CONSTRAINT fk_zone_city FOREIGN KEY (city_id) REFERENCES cities(city_id) ON DELETE CASCADE,
  CONSTRAINT ck_slope CHECK (slope_deg IS NULL OR slope_deg BETWEEN 0 AND 90)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS periods (
  period_id INT AUTO_INCREMENT PRIMARY KEY, label VARCHAR(40) NOT NULL UNIQUE,
  kind ENUM('annual','seasonal','monthly') NOT NULL DEFAULT 'annual', year SMALLINT NOT NULL, start_date DATE NOT NULL, end_date DATE NOT NULL,
  UNIQUE KEY uq_period (kind, start_date, end_date), CONSTRAINT ck_period CHECK (end_date > start_date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS environmental_readings (
  reading_id BIGINT AUTO_INCREMENT PRIMARY KEY, zone_id BIGINT NOT NULL, period_id INT NOT NULL,
  ndvi_mean FLOAT, ndvi_std FLOAT, lst_mean_c FLOAT, lst_max_c FLOAT,
  veg_pct FLOAT, built_up_pct FLOAT, open_land_pct FLOAT, water_pct FLOAT,
  road_density_km_km2 FLOAT, pop_density_per_km2 FLOAT, valid_pixel_pct FLOAT,
  sentinel_scene_count SMALLINT, landsat_scene_count SMALLINT,
  lst_percentile FLOAT, observed_risk ENUM('Low','Medium','High','Very High'),   -- derived by the ML pipeline
  UNIQUE KEY uq_reading (zone_id, period_id), KEY ix_read_period (period_id, observed_risk),
  CONSTRAINT fk_read_zone FOREIGN KEY (zone_id) REFERENCES zones(zone_id) ON DELETE CASCADE,
  CONSTRAINT fk_read_period FOREIGN KEY (period_id) REFERENCES periods(period_id) ON DELETE CASCADE,
  CONSTRAINT ck_ndvi CHECK (ndvi_mean BETWEEN -1 AND 1), CONSTRAINT ck_lst CHECK (lst_mean_c BETWEEN -20 AND 80),
  CONSTRAINT ck_veg CHECK (veg_pct BETWEEN 0 AND 100), CONSTRAINT ck_built CHECK (built_up_pct BETWEEN 0 AND 100),
  CONSTRAINT ck_open CHECK (open_land_pct BETWEEN 0 AND 100), CONSTRAINT ck_water CHECK (water_pct BETWEEN 0 AND 100),
  CONSTRAINT ck_valid CHECK (valid_pixel_pct BETWEEN 0 AND 100), CONSTRAINT ck_lstp CHECK (lst_percentile BETWEEN 0 AND 1)
) ENGINE=InnoDB;

-- ndvi_change_adj = change minus the city-wide median change. A detected change is a LEAD, not proof of cause.
CREATE TABLE IF NOT EXISTS change_detection (
  change_id BIGINT AUTO_INCREMENT PRIMARY KEY, zone_id BIGINT NOT NULL, period_from INT NOT NULL, period_to INT NOT NULL,
  ndvi_from FLOAT, ndvi_to FLOAT, ndvi_change FLOAT, ndvi_change_adj FLOAT, robust_z FLOAT, lst_change_adj_c FLOAT, built_up_change_pct FLOAT,
  change_class ENUM('Major Loss','Moderate Loss','Stable','Moderate Gain','Major Gain') NOT NULL,
  reliable BOOLEAN NOT NULL DEFAULT 1, is_significant BOOLEAN NOT NULL DEFAULT 0,
  UNIQUE KEY uq_change (zone_id, period_from, period_to), KEY ix_change_pair (period_from, period_to),
  CONSTRAINT fk_ch_zone FOREIGN KEY (zone_id) REFERENCES zones(zone_id) ON DELETE CASCADE,
  CONSTRAINT fk_ch_from FOREIGN KEY (period_from) REFERENCES periods(period_id) ON DELETE CASCADE,
  CONSTRAINT fk_ch_to FOREIGN KEY (period_to) REFERENCES periods(period_id) ON DELETE CASCADE,
  CONSTRAINT ck_ch_diff CHECK (period_from <> period_to)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS model_runs (
  model_run_id INT AUTO_INCREMENT PRIMARY KEY, task VARCHAR(60) NOT NULL DEFAULT 'heat_risk_classification',
  model_name VARCHAR(40) NOT NULL, feature_set VARCHAR(40) NOT NULL,
  features JSON NOT NULL, hyperparameters JSON, label_scheme JSON, metrics JSON, cv_scheme VARCHAR(200), train_years JSON,
  artifact_path VARCHAR(400), is_active BOOLEAN NOT NULL DEFAULT 0, trained_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  active_task VARCHAR(60) AS (IF(is_active = 1, task, NULL)) STORED,
  UNIQUE KEY uq_one_active (active_task)                        -- at most one active model per task
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS feature_importances (
  model_run_id INT NOT NULL, feature VARCHAR(80) NOT NULL, importance FLOAT NOT NULL, PRIMARY KEY (model_run_id, feature),
  CONSTRAINT fk_fi_model FOREIGN KEY (model_run_id) REFERENCES model_runs(model_run_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- prediction_basis: out_of_fold = zone's block was not in training; holdout; operational = scoring new data
CREATE TABLE IF NOT EXISTS heat_risk_predictions (
  prediction_id BIGINT AUTO_INCREMENT PRIMARY KEY, zone_id BIGINT NOT NULL, period_id INT NOT NULL, model_run_id INT NOT NULL,
  predicted_risk ENUM('Low','Medium','High','Very High') NOT NULL,
  prob_low FLOAT NOT NULL, prob_medium FLOAT NOT NULL, prob_high FLOAT NOT NULL, prob_very_high FLOAT NOT NULL,
  risk_score FLOAT NOT NULL, prediction_basis ENUM('out_of_fold','holdout','operational') NOT NULL DEFAULT 'out_of_fold',
  UNIQUE KEY uq_pred (zone_id, period_id, model_run_id), KEY ix_pred_period (period_id, predicted_risk),
  CONSTRAINT fk_pr_zone FOREIGN KEY (zone_id) REFERENCES zones(zone_id) ON DELETE CASCADE,
  CONSTRAINT fk_pr_period FOREIGN KEY (period_id) REFERENCES periods(period_id) ON DELETE CASCADE,
  CONSTRAINT fk_pr_model FOREIGN KEY (model_run_id) REFERENCES model_runs(model_run_id) ON DELETE CASCADE,
  CONSTRAINT ck_pr_sum CHECK (ABS(prob_low + prob_medium + prob_high + prob_very_high - 1) < 0.01),
  CONSTRAINT ck_pr_score CHECK (risk_score BETWEEN 0 AND 3)
) ENGINE=InnoDB;

-- 'signature' says WHAT the satellite saw, not WHY. Confirm on the ground; `status` is the review workflow.
CREATE TABLE IF NOT EXISTS anomalies (
  anomaly_id BIGINT AUTO_INCREMENT PRIMARY KEY, zone_id BIGINT NOT NULL, period_id INT NOT NULL,
  ndvi_change FLOAT NOT NULL, ndvi_change_adj FLOAT NOT NULL, robust_z FLOAT NOT NULL, area_lost_ha FLOAT, built_up_change_pct FLOAT,
  signature ENUM('vegetation_loss_with_built_up_gain','vegetation_loss_only') NOT NULL,
  persisted_next_period BOOLEAN NULL, severity ENUM('Low','Medium','High') NOT NULL,
  status ENUM('new','under_review','confirmed','dismissed') NOT NULL DEFAULT 'new', reviewer_notes TEXT,
  detected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_anom (zone_id, period_id), KEY ix_anom_period (period_id, severity), KEY ix_anom_status (status),
  CONSTRAINT fk_an_zone FOREIGN KEY (zone_id) REFERENCES zones(zone_id) ON DELETE CASCADE,
  CONSTRAINT fk_an_period FOREIGN KEY (period_id) REFERENCES periods(period_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- priority_score = weighted sum of the four 0-1 components (weights in ml/config.py). est_cooling_c is indicative only.
CREATE TABLE IF NOT EXISTS recommendations (
  recommendation_id BIGINT AUTO_INCREMENT PRIMARY KEY, zone_id BIGINT NOT NULL, period_id INT NOT NULL, model_run_id INT NULL,
  rec_type ENUM('new_plantation','restore_vegetation','shade_and_green_roofs','protect_existing_green') NOT NULL,
  priority_rank INT NOT NULL, priority_score FLOAT NOT NULL,
  heat_component FLOAT NOT NULL, population_component FLOAT NOT NULL, suitability_component FLOAT NOT NULL, cooling_component FLOAT NOT NULL,
  plantable_area_ha FLOAT, est_cooling_c FLOAT, rationale TEXT, created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_rec (zone_id, period_id), KEY ix_rec_rank (period_id, priority_rank),
  CONSTRAINT fk_rc_zone FOREIGN KEY (zone_id) REFERENCES zones(zone_id) ON DELETE CASCADE,
  CONSTRAINT fk_rc_period FOREIGN KEY (period_id) REFERENCES periods(period_id) ON DELETE CASCADE,
  CONSTRAINT fk_rc_model FOREIGN KEY (model_run_id) REFERENCES model_runs(model_run_id) ON DELETE SET NULL,
  CONSTRAINT ck_rc_rank CHECK (priority_rank >= 1), CONSTRAINT ck_rc_score CHECK (priority_score BETWEEN 0 AND 1)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS regression_results (
  regression_id INT AUTO_INCREMENT PRIMARY KEY, city_id INT NOT NULL, method VARCHAR(60) NOT NULL, period_id INT NULL,
  coefficient FLOAT NOT NULL, unit VARCHAR(120) NOT NULL, ci_low FLOAT, ci_high FLOAT, r_squared FLOAT, n_obs INT, controls VARCHAR(200),
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_rg_city FOREIGN KEY (city_id) REFERENCES cities(city_id) ON DELETE CASCADE,
  CONSTRAINT fk_rg_period FOREIGN KEY (period_id) REFERENCES periods(period_id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ===================== VIEWS (what the API reads) =====================
CREATE OR REPLACE VIEW v_latest_period AS
SELECT m.city_id, MAX(p.period_id) AS period_id, MAX(p.year) AS year
FROM (SELECT z.city_id, MAX(p2.start_date) AS max_start FROM environmental_readings r
        JOIN zones z ON z.zone_id = r.zone_id JOIN periods p2 ON p2.period_id = r.period_id GROUP BY z.city_id) m
JOIN periods p ON p.start_date = m.max_start GROUP BY m.city_id;

-- one row per zone x period: readings + observed/predicted (active model) risk + recommendation + alert flag
CREATE OR REPLACE VIEW v_zone_period AS
SELECT z.zone_id, z.city_id, z.zone_code, z.ward_name, z.area_km2, z.elevation_m, z.slope_deg, z.geometry_json, z.lon, z.lat,
       z.min_lon, z.min_lat, z.max_lon, z.max_lat, p.period_id, p.year,
       r.ndvi_mean, r.ndvi_std, r.lst_mean_c, r.veg_pct, r.built_up_pct, r.open_land_pct, r.water_pct,
       r.road_density_km_km2, r.pop_density_per_km2, r.valid_pixel_pct, r.lst_percentile, r.observed_risk,
       hp.predicted_risk, hp.risk_score, hp.prob_low, hp.prob_medium, hp.prob_high, hp.prob_very_high, hp.prediction_basis,
       rec.rec_type, rec.priority_rank, rec.priority_score, rec.est_cooling_c, rec.plantable_area_ha,
       EXISTS (SELECT 1 FROM anomalies a WHERE a.zone_id = z.zone_id AND a.period_id = p.period_id) AS has_anomaly
FROM environmental_readings r
JOIN zones z ON z.zone_id = r.zone_id JOIN periods p ON p.period_id = r.period_id
LEFT JOIN model_runs mr ON mr.is_active = 1 AND mr.task = 'heat_risk_classification'
LEFT JOIN heat_risk_predictions hp ON hp.zone_id = r.zone_id AND hp.period_id = r.period_id AND hp.model_run_id = mr.model_run_id
LEFT JOIN recommendations rec ON rec.zone_id = r.zone_id AND rec.period_id = r.period_id;

CREATE OR REPLACE VIEW v_zone_map_latest AS
SELECT vp.* FROM v_zone_period vp JOIN v_latest_period lp ON lp.city_id = vp.city_id AND lp.period_id = vp.period_id;

CREATE OR REPLACE VIEW v_zone_timeseries AS
SELECT r.zone_id, p.year, p.label AS period_label, r.ndvi_mean, r.lst_mean_c, r.veg_pct, r.built_up_pct, r.lst_percentile, r.observed_risk
FROM environmental_readings r JOIN periods p ON p.period_id = r.period_id;

-- NOTE: risk classes are RELATIVE within each year (the same count every year), so trend charts must use these
-- absolute indicators. (A 90th-percentile column is not here: MySQL lacks percentile_cont; the API computes it.)
CREATE OR REPLACE VIEW v_city_period_summary AS
SELECT z.city_id, p.year, ROUND(AVG(r.ndvi_mean), 4) AS avg_ndvi, ROUND(AVG(r.lst_mean_c), 2) AS avg_lst_c,
       ROUND(MAX(r.lst_mean_c), 2) AS max_lst_c, SUM(r.lst_mean_c >= 40) AS n_zones_lst_ge_40c,
       ROUND(AVG(r.veg_pct), 2) AS avg_veg_pct, ROUND(SUM(r.veg_pct / 100 * z.area_km2) * 100, 1) AS vegetated_area_ha,
       ROUND(AVG(r.built_up_pct), 2) AS avg_built_up_pct, COUNT(*) AS n_zones
FROM environmental_readings r JOIN zones z ON z.zone_id = r.zone_id JOIN periods p ON p.period_id = r.period_id
GROUP BY z.city_id, p.year;