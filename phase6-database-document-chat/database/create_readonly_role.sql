-- Run as a PostgreSQL administrator. CHANGE the password before any real use.
-- (The Docker setup runs this automatically; the dev password matches .env.example.)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'phase6_reader') THEN
        CREATE ROLE phase6_reader LOGIN PASSWORD 'admin123';
    END IF;
END
$$;
GRANT CONNECT ON DATABASE opencart_phase6 TO phase6_reader;
GRANT USAGE ON SCHEMA public TO phase6_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO phase6_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO phase6_reader;
-- The application also opens a read-only transaction and applies a statement timeout.
