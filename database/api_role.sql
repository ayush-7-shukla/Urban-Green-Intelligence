-- =====================================================================
-- Least-privilege database user for the web API.
-- The API can READ everything and change ONLY the review fields of an anomaly.
-- It cannot drop, truncate, or alter any other data, so a bug or leaked
-- credential in the API cannot damage your satellite results.
--
--   psql -d urban_green -v api_password='choose-a-strong-password' -f database/api_role.sql
-- =====================================================================
SELECT format('CREATE ROLE ugi_api LOGIN PASSWORD %L', :'api_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ugi_api') \gexec
SELECT format('ALTER ROLE ugi_api PASSWORD %L', :'api_password') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO ugi_api', current_database()) \gexec

GRANT USAGE ON SCHEMA public TO ugi_api;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO ugi_api;
GRANT UPDATE (status, reviewer_notes) ON anomalies TO ugi_api;
-- tables/views created later by re-running schema.sql stay readable:
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO ugi_api;
