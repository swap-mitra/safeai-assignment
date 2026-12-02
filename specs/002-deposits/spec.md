# Deposits

POST /accounts/{id}/deposits accepts a positive integer amount_paise and returns 200 with the updated account. Reject invalid amounts with 400, unknown accounts with 404 and balance overflow with 409. Refusal preserves the balance.
