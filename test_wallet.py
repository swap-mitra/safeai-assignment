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

    def request(self, method, path, body=None):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None,
                         {"Content-Type": "application/json"})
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

    def deposit(self, account, amount):
        return self.request("POST", f"/accounts/{account}/deposits", {"amount_paise": amount})

    def balance(self, account):
        status, data = self.request("GET", f"/accounts/{account}")
        self.assertEqual(status, 200)
        return data["balance_paise"]

    def transfer(self, sender, recipient, amount):
        return self.request("POST", "/transfers", {"from_account_id": sender,
                            "to_account_id": recipient, "amount_paise": amount})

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
