# Implementation plan

Acquire the SQLite write transaction before checking both accounts. Conditionally debit, credit within range, and commit together. Exercise concurrent requests against the same funded account.
