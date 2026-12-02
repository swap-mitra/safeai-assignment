# Wallet API

Run `python server.py` with Python 3.11 or later. The service listens on `http://127.0.0.1:8000` and creates `wallet.sqlite3` in the working directory. Run `python -m unittest -v` for the HTTP integration tests. Both commands use the Python standard library.

| Method and path | JSON request | Success |
| --- | --- | --- |
| POST /accounts | Empty body or `{}` | 201 with `id` and `balance_paise` |
| GET /accounts/{id} | | 200 with the account and its balance |
| POST /accounts/{id}/deposits | `{"amount_paise":100}` | 200 with the updated account |
| POST /transfers | `{"from_account_id":"<sender>","to_account_id":"<recipient>","amount_paise":80}` | 200 with the committed transfer details |

Amounts are positive integer paise. Refusals return a JSON error code, for example `{"error":"insufficient_funds"}` with HTTP 409.

## Try a transfer

With the server running, paste this into a second PowerShell window. It creates two accounts, deposits 100 paise, sends 80 and reads both balances.

```powershell
$api = 'http://127.0.0.1:8000'
$sender = Invoke-RestMethod -Method Post -Uri "$api/accounts"
$recipient = Invoke-RestMethod -Method Post -Uri "$api/accounts"
Invoke-RestMethod -Method Post -Uri "$api/accounts/$($sender.id)/deposits" -ContentType 'application/json' -Body '{"amount_paise":100}'
$transfer = @{ from_account_id = $sender.id; to_account_id = $recipient.id; amount_paise = 80 } | ConvertTo-Json
$headers = @{ 'Idempotency-Key' = [guid]::NewGuid().ToString() }
Invoke-RestMethod -Method Post -Uri "$api/transfers" -ContentType 'application/json' -Headers $headers -Body $transfer
Invoke-RestMethod -Uri "$api/accounts/$($sender.id)"
Invoke-RestMethod -Uri "$api/accounts/$($recipient.id)"
```

The final balances should be 20 and 80 paise. Repeat the transfer command with the same headers to replay its result. The balances should still be 20 and 80.

## Retrying deposits and transfers

Send one optional `Idempotency-Key` header, for example `Idempotency-Key: payment-42`. Use a fresh key for each intended movement and reuse it on retries. Keys are case-sensitive and accept 1–128 visible ASCII characters without spaces. A matching retry returns the original success response, including the balance at the time of a deposit. The key and response persist in SQLite alongside the balance change.

Reusing a committed key for another operation, account or amount returns HTTP 409 with `idempotency_key_conflict`. Failed requests leave the key available. Omitting the header processes each request independently.

## Design

`server.py` handles HTTP. `wallet.py` owns validation, SQL and transaction boundaries. A transfer acquires SQLite's write lock before reading either account. The debit and credit commit together, and an exception rolls both back. SQLite serializes writers, which suits the size of this service.

Each feature has a specification, implementation plan and task checklist under [specs](specs/). The tests exercise the API over HTTP using a temporary database, including simultaneous requests and reopening the service against the same file.

## One thing I would change

I would add an append-only movement history. Recording every deposit and transfer alongside the balance update would let an operator reconstruct an account balance and explain how it changed.
