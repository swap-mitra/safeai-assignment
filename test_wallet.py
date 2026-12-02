import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path

from server import make_server
from wallet import MAX_PAISE


class WalletAPITests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "wallet.sqlite3"
        self.start_server()
        self.addCleanup(self.stop_server)

    def start_server(self):
        self.server = make_server(self.path, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02})
        self.thread.start()

    def stop_server(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method, path, body=None, key=None):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        headers = {"Content-Type": "application/json"}
        if key is not None:
            headers["Idempotency-Key"] = key
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None,
                         headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def create(self, amount=0):
        status, account = self.request("POST", "/accounts")
        self.assertEqual((status, account["balance_paise"]), (201, 0))
        account_id = account["id"]
        if amount:
            self.assertEqual(self.deposit(account_id, amount),
                             (200, {"id": account_id, "balance_paise": amount}))
        return account_id

    def deposit(self, account, amount, key=None):
        return self.request("POST", f"/accounts/{account}/deposits", {"amount_paise": amount}, key)

    def balance(self, account):
        status, data = self.request("GET", f"/accounts/{account}")
        self.assertEqual(status, 200)
        return data["balance_paise"]

    def transfer(self, sender, recipient, amount, key=None):
        return self.request("POST", "/transfers", {"from_account_id": sender,
                            "to_account_id": recipient, "amount_paise": amount}, key)

    def test_deposit_replays_original_result_after_restart(self):
        a = self.create()
        original = self.deposit(a, 70, "first")
        self.assertEqual(original, (200, {"id": a, "balance_paise": 70}))
        self.deposit(a, 30, "second")
        self.stop_server()
        self.start_server()
        self.assertEqual(self.deposit(a, 70, "first"), original)
        self.assertEqual(self.balance(a), 100)

    def test_key_conflict_and_invalid_key(self):
        a, b = self.create(), self.create()
        self.deposit(a, 10, "same")
        conflict = (409, {"error": "idempotency_key_conflict"})
        self.assertEqual(self.deposit(a, 20, "same"), conflict)
        self.assertEqual(self.deposit(b, 10, "same"), conflict)
        self.assertEqual(self.transfer(a, b, 10, "same"), conflict)
        self.assertEqual(self.deposit(a, 10, "")[0], 400)
        self.assertEqual((self.balance(a), self.balance(b)), (10, 0))

    def test_concurrent_retries_after_refused_transfer(self):
        a, b = self.create(), self.create()
        self.assertEqual(self.transfer(a, b, 100, "payment")[0], 409)
        self.deposit(a, 100)
        ready = threading.Barrier(4)

        def retry():
            ready.wait(timeout=5)
            return self.transfer(a, b, 100, "payment")

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(retry) for _ in range(4)]
            expected = (200, {"from_account_id": a, "to_account_id": b, "amount_paise": 100})
            self.assertEqual([task.result() for task in futures], [expected] * 4)
        self.assertEqual((self.balance(a), self.balance(b)), (0, 100))

    def test_successful_transfer(self):
        a, b = self.create(100), self.create(5)
        self.assertEqual(self.transfer(a, b, 100)[0], 200)
        self.assertEqual((self.balance(a), self.balance(b)), (0, 105))

    def test_insufficient_funds(self):
        a, b = self.create(100), self.create(5)
        self.assertEqual(self.transfer(a, b, 101), (409, {"error": "insufficient_funds"}))
        self.assertEqual((self.balance(a), self.balance(b)), (100, 5))

    def test_overflow_rolls_back_debit(self):
        a, b = self.create(1), self.create(MAX_PAISE)
        self.assertEqual(self.transfer(a, b, 1), (409, {"error": "balance_limit"}))
        self.assertEqual((self.balance(a), self.balance(b)), (1, MAX_PAISE))

    def test_invalid_requests(self):
        a, b = self.create(10), self.create()
        for amount in (0, -1, 1.1, True, "10", MAX_PAISE + 1):
            self.assertEqual(self.deposit(a, amount)[0], 400)
            self.assertEqual(self.transfer(a, b, amount)[0], 400)
        self.assertEqual(self.transfer(a, a, 1)[0], 400)
        self.assertEqual(self.transfer(a, "missing", 1)[0], 404)
        self.assertEqual(self.deposit("missing", 1)[0], 404)
        self.assertEqual(self.request("GET", "/accounts/missing")[0], 404)
        self.assertEqual((self.balance(a), self.balance(b)), (10, 0))

    def test_restart(self):
        a = self.create(123)
        self.stop_server()
        self.start_server()
        self.assertEqual(self.balance(a), 123)

    def test_competing_transfers(self):
        a, b = self.create(100), self.create()
        ready = threading.Barrier(4)

        def send():
            ready.wait(timeout=5)
            return self.transfer(a, b, 30)[0]

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(send) for _ in range(4)]
            self.assertCountEqual([task.result() for task in futures], [200, 200, 200, 409])
        self.assertEqual((self.balance(a), self.balance(b)), (10, 90))
