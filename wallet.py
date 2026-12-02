import json
import sqlite3
from contextlib import closing, contextmanager
from uuid import uuid4


MAX_PAISE = 2**63 - 1


class WalletError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def validate_amount(amount):
    if type(amount) is not int or not 1 <= amount <= MAX_PAISE:
        raise WalletError(400, "invalid_amount")


class Wallet:
    def __init__(self, path):
        self.path = path
        with self.transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY NOT NULL,
                    balance_paise INTEGER NOT NULL DEFAULT 0
                        CHECK(typeof(balance_paise) = 'integer' AND balance_paise >= 0)
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS idempotency (
                    key TEXT PRIMARY KEY NOT NULL,
                    request TEXT NOT NULL,
                    response TEXT NOT NULL
                )
            """)

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def account(db, account_id):
        row = db.execute("SELECT balance_paise FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise WalletError(404, "account_not_found")
        return {"id": account_id, "balance_paise": row[0]}

    def create(self):
        account_id = str(uuid4())
        with self.transaction() as db:
            db.execute("INSERT INTO accounts (id) VALUES (?)", (account_id,))
            return self.account(db, account_id)

    def read(self, account_id):
        with closing(sqlite3.connect(self.path)) as db:
            return self.account(db, account_id)

    @staticmethod
    def credit(db, account_id, amount):
        updated = db.execute("""
            UPDATE accounts SET balance_paise = balance_paise + ?
            WHERE id = ? AND balance_paise <= ?
        """, (amount, account_id, MAX_PAISE - amount))
        if updated.rowcount == 0:
            raise WalletError(409, "balance_limit")

    def apply_movement(self, key, details, apply):
        with self.transaction() as db:
            if key is None:
                return apply(db)
            request = json.dumps(details)
            saved = db.execute("SELECT request, response FROM idempotency WHERE key = ?", (key,)).fetchone()
            if saved:
                if saved[0] != request:
                    raise WalletError(409, "idempotency_key_conflict")
                return json.loads(saved[1])
            result = apply(db)
            db.execute("INSERT INTO idempotency (key, request, response) VALUES (?, ?, ?)",
                       (key, request, json.dumps(result)))
            return result

    def deposit(self, account_id, amount, key=None):
        validate_amount(amount)

        def apply(db):
            self.account(db, account_id)
            self.credit(db, account_id, amount)
            return self.account(db, account_id)

        return self.apply_movement(key, ("deposit", account_id, amount), apply)

    def transfer(self, sender, recipient, amount, key=None):
        validate_amount(amount)
        if not all(isinstance(key, str) and key for key in (sender, recipient)) or sender == recipient:
            raise WalletError(400, "invalid_accounts")

        def apply(db):
            self.account(db, sender)
            self.account(db, recipient)
            debit = db.execute("""
                UPDATE accounts SET balance_paise = balance_paise - ?
                WHERE id = ? AND balance_paise >= ?
            """, (amount, sender, amount))
            if debit.rowcount == 0:
                raise WalletError(409, "insufficient_funds")
            self.credit(db, recipient, amount)
            return {"from_account_id": sender, "to_account_id": recipient, "amount_paise": amount}

        return self.apply_movement(key, ("transfer", sender, recipient, amount), apply)
