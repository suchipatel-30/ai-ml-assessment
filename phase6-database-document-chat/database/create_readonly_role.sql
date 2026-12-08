-- Run as a PostgreSQL administrator. Replace the password before use.
CREATE ROLE phase6_reader LOGIN PASSWORD 'change_me';
GRANT CONNECT ON DATABASE opencart_phase6 TO phase6_reader;
GRANT USAGE ON SCHEMA public TO phase6_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO phase6_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO phase6_reader;
-- The application also opens a read-only transaction and applies a statement timeout.
