# Transfers

POST /transfers accepts from_account_id, to_account_id and amount_paise. Return 200 on commit, 404 for an unknown account, 400 for invalid amounts or identical accounts, and 409 for insufficient funds or destination overflow. Refusal changes neither account. Concurrent transfers conserve money.
