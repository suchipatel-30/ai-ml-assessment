# Database Chat architecture

## Flow
User question -> normalize and handle guards (empty / greeting / help / prohibited DDL)
-> quick-query template **or** cached SQL **or** configured Ollama model writes SQL from schema, examples and recent question/SQL context
-> SQLGlot parse and allowlist validation -> enforced SELECT limit / write validation
-> PostgreSQL transaction + statement timeout (one automatic repair attempt after validation or execution error)
-> reads return rows; writes commit and clear cached results -> Streamlit shows SQL and results.

See `how_it_works.md` for the step-by-step description shown in the app.

## Security layers
1. Connect using the dedicated `phase6_app` PostgreSQL login with SELECT/INSERT/UPDATE/DELETE grants on app tables.
2. Parse SQL with SQLGlot using the PostgreSQL dialect.
3. Accept one SELECT, INSERT, UPDATE or DELETE statement only.
4. Reject DDL, comments, SELECT INTO, locking clauses, unknown tables and non-public schemas.
5. Apply an application-controlled maximum LIMIT to reads (a smaller LIMIT from the query is kept).
6. Execute in a transaction with `statement_timeout`; writes commit after successful execution.
7. Keep database credentials in `.env`, never in source control.

The database role is the primary authorization boundary. SQL parsing is defense in depth, not a substitute for database permissions.

## Tables (13)
- Customer 1 -> many Address, many Order, many Review, many Wishlist rows
- Order 1 -> many Order Product, many Order History; Order -> optional Coupon
- Product 1 -> many Order Product, many Review; Product -> Manufacturer; Product 1 -> 1 Product Description
- Product many <-> many Category through Product To Category; Category may have a parent Category

## Scope
The schema is a compact PostgreSQL teaching implementation modeled on core OpenCart concepts. It is not a complete schema migration for every OpenCart release or extension.
