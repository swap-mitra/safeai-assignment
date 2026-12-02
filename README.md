# Wallet API

Run `python server.py` with Python 3.11 or later. The service listens on `http://127.0.0.1:8000` and creates `wallet.sqlite3` in the working directory. Run `python -m unittest -v` for the HTTP integration tests. Both commands use the Python standard library.

| Method and path | JSON request | Success |
| --- | --- | --- |
| POST /accounts | Empty body or `{}` | 201 with `id` and `balance_paise` |
| GET /accounts/{id} | | 200 with the account and its balance |
| POST /accounts/{id}/deposits | `{"amount_paise":100}` | 200 with the updated account |
| POST /transfers | `{"from_account_id":"<sender>","to_account_id":"<recipient>","amount_paise":80}` | 200 with the committed transfer details |

Amounts are positive integer paise. Refusals return a JSON error code, for example `{"error":"insufficient_funds"}` with HTTP 409.

## Design

`server.py` handles HTTP. `wallet.py` owns validation, SQL and transaction boundaries. A transfer acquires SQLite's write lock before reading either account. The debit and credit commit together, and an exception rolls both back. SQLite serializes writers, which suits the size of this service.

Each feature has a specification, implementation plan and task checklist under [specs](specs/). The tests exercise the API over HTTP using a temporary database, including simultaneous requests and reopening the service against the same file.

## One thing I would change

I would add idempotency keys to deposits and transfers. Today a client that loses a success response can retry and move money twice. I would store the key, request details and result in the same transaction as the balance change so a retry can recover the original result.
