# Implementation plan

Use signed 64-bit integer paise. Increment inside a SQLite write transaction and guard the upper bound before writing.
