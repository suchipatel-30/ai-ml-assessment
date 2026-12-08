# Database Chat architecture

## Flow
User question -> Qwen SQL generation -> SQLGlot parse/allowlist validation -> enforced LIMIT
-> PostgreSQL read-only transaction + statement timeout -> rows -> Streamlit display.

## Security layers
1. Connect using a dedicated PostgreSQL login with SELECT grants only.
2. Parse SQL with SQLGlot using the PostgreSQL dialect.
3. Accept one SELECT statement only.
4. Reject write/DDL commands, comments, SELECT INTO, locking clauses, unknown tables and non-public schemas.
5. Apply an application-controlled maximum LIMIT.
6. Execute inside `SET TRANSACTION READ ONLY` with `statement_timeout`.
7. Keep database credentials in `.env`, never in source control.

The database role is the primary authorization boundary. SQL parsing is defense in depth, not a substitute for database permissions.

## Core relationships
- Customer 1 -> many Address
- Customer 1 -> many Order
- Order 1 -> many Order Product
- Product 1 -> many Order Product
- Product many <-> many Category through Product To Category
- Product 1 -> 1 Product Description
- Category may have a parent Category

## Scope
The schema is a compact PostgreSQL teaching implementation modeled on core OpenCart concepts. It is not a complete schema migration for every OpenCart release or extension.
