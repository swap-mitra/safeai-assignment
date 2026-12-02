# Idempotent money movements

Deposits and transfers accept an optional Idempotency-Key header. A successful request binds the key to the operation, accounts, amount and response for the lifetime of the database. Concurrent or later matching requests receive the original HTTP 200 result. Reusing a committed key for a different valid operation returns HTTP 409. Failed operations leave the key available for retry.
