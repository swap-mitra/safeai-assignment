# Implementation plan

Expose POST /accounts and GET /accounts/{id}. Generate UUIDs server-side and persist accounts in SQLite. Use a connection per operation and a database constraint on balance type and range.
