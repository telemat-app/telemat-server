"""Has a bridge make its tables in a new database, for to_sqlite.py: python3 make_schema.py <network> <folder> <bridge's command>.

A bridge only makes those of its messenger once it has talked to a homeserver: this is as much of one as it takes.
"""
import http.server
import json
import pathlib
import sqlite3
import string
import subprocess
import sys
import threading
import time

HERE = pathlib.Path(__file__).parent
PORT = 8999


class Homeserver(http.server.BaseHTTPRequestHandler):
    bot = ""

    def do_GET(self):
        answer = {"versions": ["v1.1", "v1.11"], "user_id": self.bot, "device_id": "SCHEMA"}
        body = json.dumps(answer).encode()
        # No websocket: the bridge tries again until it's ended.
        self.send_response(502 if "as_sync" in self.path else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_PUT = do_GET

    def log_message(self, *_args):
        pass


def main(network: str, folder: pathlib.Path, command: list[str]) -> None:
    Homeserver.bot = f"@{network}bot:localhost"
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Homeserver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    nothing = "none" * 8
    config = string.Template((HERE / "bridge.yaml").read_text()).substitute(
        HOMESERVER=f"http://127.0.0.1:{PORT}", SERVER_NAME="localhost", ID=network, BOT=f"{network}bot", NAME=network,
        AS_TOKEN=nothing, HS_TOKEN=nothing, PUPPET_TOKEN=nothing, PREFIX=f"{network}_", USER_ID="@nobody:localhost",
        DATA=folder, PICKLE_KEY=nothing, REQUIRE_ENCRYPTION="false", NETWORK_CONFIG=json.dumps({"api_id": 1, "api_hash": nothing} if network == "telegram" else {}),
    )
    # The device's bridge makes the tables for its keys itself.
    config = config.replace("    allow: true\n    default: true\n    require: false\n", "    allow: false\n")
    config = config.replace("    queue:\n        manual: true\n", "")
    (folder / "schema.yaml").write_text(config)
    bridge = subprocess.Popen([*command, "-c", folder / "schema.yaml"], stdout=open(folder / "schema.log", "w"), stderr=subprocess.STDOUT)
    tables, since = 0, time.monotonic()
    try:
        # Until there are no more for a while.
        while time.monotonic() - since < 6:
            time.sleep(0.5)
            if bridge.poll() is not None:
                raise SystemExit(f"The bridge ended with {bridge.returncode}, see {folder}/schema.log")
            database = sqlite3.connect(folder / "bridge.db")
            now = database.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]
            database.close()
            if now != tables:
                tables, since = now, time.monotonic()
    finally:
        bridge.terminate()
        bridge.wait(20)
        (folder / "schema.yaml").unlink()
    print(f"{tables} tables and indexes")


if __name__ == "__main__":
    main(sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3:])
