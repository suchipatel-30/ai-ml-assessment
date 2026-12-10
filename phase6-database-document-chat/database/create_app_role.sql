-- Run as a PostgreSQL administrator. Change the example password before real use.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'phase6_app') THEN
        CREATE ROLE phase6_app LOGIN PASSWORD 'admin123';
    END IF;
END
$$;
-- Also synchronize credentials when this file is reapplied to an existing Docker volume.
ALTER ROLE phase6_app WITH LOGIN PASSWORD 'admin123';
GRANT CONNECT ON DATABASE opencart_phase6 TO phase6_app;
GRANT USAGE ON SCHEMA public TO phase6_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO phase6_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO phase6_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO phase6_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO phase6_app;
