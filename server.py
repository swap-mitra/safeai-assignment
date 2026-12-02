import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from wallet import Wallet, WalletError


class Handler(BaseHTTPRequestHandler):
    def body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 65536:
                raise WalletError(400, "invalid_body_length")
            data = json.loads(self.rfile.read(length)) if length else {}
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeError, RecursionError):
            pass
        raise WalletError(400, "invalid_json")

    def idempotency_key(self):
        values = self.headers.get_all("Idempotency-Key")
        if values is None:
            return None
        if len(values) != 1 or not re.fullmatch(r"[!-~]{1,128}", values[0]):
            raise WalletError(400, "invalid_idempotency_key")
        return values[0]

    def dispatch(self):
        path = urlsplit(self.path).path
        wallet = self.server.wallet
        if self.command == "POST":
            body = self.body()
            if path == "/accounts":
                return 201, wallet.create()
            match = re.fullmatch(r"/accounts/([^/]+)/deposits", path)
            if match:
                return 200, wallet.deposit(match[1], body.get("amount_paise"), self.idempotency_key())
            if path == "/transfers":
                return 200, wallet.transfer(body.get("from_account_id"), body.get("to_account_id"),
                                            body.get("amount_paise"), self.idempotency_key())
        elif self.command == "GET":
            match = re.fullmatch(r"/accounts/([^/]+)", path)
            if match:
                return 200, wallet.read(match[1])
        raise WalletError(404, "route_not_found")

    def respond(self):
        try:
            status, result = self.dispatch()
        except WalletError as error:
            status, result = error.status, {"error": error.code}
        payload = json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = respond
    do_POST = respond


def make_server(path, port):
    wallet = Wallet(path)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.wallet = wallet
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="wallet.sqlite3")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with make_server(args.db, args.port) as server:
        print(f"Wallet API at http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
