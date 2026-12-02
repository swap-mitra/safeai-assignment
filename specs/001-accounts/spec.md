# Accounts and balances

Creating an account returns 201 with a unique ID and zero integer paise. Reading it returns 200 with the current balance. An unknown ID returns 404. A restart preserves committed balances.
