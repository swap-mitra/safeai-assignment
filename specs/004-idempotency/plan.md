# Implementation plan

Add a SQLite table keyed by the client-provided key. Under the existing write transaction, compare the stored operation details before touching balances. For a new key, apply the mutation and insert its result before committing. Test replay through HTTP, including after restart and during overlapping requests.
