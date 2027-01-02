"""Checks synapse-modules/batch_send.py against a test homeserver: python3 tests/batch_send_test.py

The homeserver is the one of telemat-web's browser scenarios (telemat/scenarios/run.mjs starts it), a container
"tabtest-hs" on 127.0.0.1:8611. The module and an app service for it are put in there first.
"""
import itertools
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOMESERVER = "http://127.0.0.1:8611"
CONTAINER = "tabtest-hs"
MODULE = Path(__file__).parent.parent / "synapse-modules/batch_send.py"
TOKEN = "bstest_as"
SETUP = """
import yaml
registration = {"id": "bstest", "url": None, "as_token": "bstest_as", "hs_token": "bstest_hs", "rate_limited": False,
                "sender_localpart": "bstestbot", "namespaces": {"users": [{"regex": "@bst_.*", "exclusive": True}]}}
open("/data/bstest.yaml", "w").write(yaml.dump(registration))
config = yaml.safe_load(open("/data/homeserver.yaml"))
config["app_service_config_files"] = ["/data/bstest.yaml"]
config["modules"] = [{"module": "batch_send.BatchSend", "config": {}}]
open("/data/homeserver.yaml", "w").write(yaml.dump(config))
import site
open(site.getsitepackages()[0] + "/telemat.pth", "w").write("/data/modules")
"""

run = str(int(time.time()))
bot, anna = "@bstestbot:tabtest.local", f"@bst_{run}:tabtest.local"
failures = 0


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True, **kwargs)


def check(name, found, expected):
    global failures
    failures += found != expected
    print("✓" if found == expected else "✗", name, "" if found == expected else f"- {found} instead of {expected}")


def request(method, path, body=None, user=bot, token=TOKEN):
    if token == TOKEN:
        path += ("&" if "?" in path else "?") + "user_id=" + urllib.parse.quote(user)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    return json.load(urllib.request.urlopen(urllib.request.Request(HOMESERVER + path, data, headers, method=method)))


def register(user):
    request("POST", "/_matrix/client/v3/register", {"type": "m.login.application_service", "username": user[1:].split(":")[0]})


def make_room(preset):
    return request("POST", "/_matrix/client/v3/createRoom", {"preset": preset, "room_version": "11"})["room_id"]


def messages(count, name, sender=anna, since=1_700_000_000_000):
    return [
        {"type": "m.room.message", "sender": sender, "content": {"msgtype": "m.text", "body": f"{name}{i}"},
         "origin_server_ts": since + i, "event_id": f"${name}{i}"}
        for i in range(count)
    ]


def batch_path(room):
    return f"/_synapse/client/telemat/batch_send?room_id={room}"


def send(room, events, forward=True):
    return request("POST", batch_path(room), {"forward": forward, "events": events})["event_ids"]


def count(room):
    chunk = request("GET", f"/_matrix/client/v3/rooms/{room}/messages?dir=b&limit=900")["chunk"]
    return sum(event["type"] == "m.room.message" for event in chunk)


docker("exec", CONTAINER, "mkdir", "-p", "/data/modules")
docker("cp", str(MODULE), f"{CONTAINER}:/data/modules/batch_send.py")
docker("exec", "-i", CONTAINER, "python", "-", input=SETUP)
docker("restart", CONTAINER)
for _ in range(60):
    try:
        urllib.request.urlopen(HOMESERVER + "/health")
        break
    except OSError:
        time.sleep(1)

register(anna)
room = make_room("public_chat")
request("POST", f"/_matrix/client/v3/join/{room}", {}, anna)

first = send(room, messages(20, "f"))
check("a batch sent again, and longer, adds only what's new", (send(room, messages(25, "f"))[:20], count(room)), (first, 25))

forget = "import sqlite3; db = sqlite3.connect('/data/batch_send.db'); db.execute('DELETE FROM sent'); db.commit()"
docker("exec", CONTAINER, "python", "-c", forget)
check("what's there already is found without its names", (send(room, messages(30, "f"))[:20], count(room)), (first, 30))

older = send(room, messages(20, "b"), forward=False)
check("older messages sent again aren't there twice", (send(room, messages(20, "b"), forward=False), count(room)), (older, 50))

body = json.dumps({"forward": True, "events": messages(300, "g")}).encode()
with socket.create_connection(("127.0.0.1", 8611)) as connection:
    head = f"POST {batch_path(room)}&user_id={urllib.parse.quote(bot)} HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {TOKEN}\r\n"
    connection.sendall((head + f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body)
    time.sleep(1)
time.sleep(2)
stopped = count(room)
time.sleep(2)
check("a batch stops once its bridge is gone", (stopped < 350, count(room)), (True, stopped))
check("and goes on where it stopped", (len(set(send(room, messages(300, "g")))), count(room)), (300, 350))

left = f"@bst_x{run}:tabtest.local"
register(left)
group = make_room("private_chat")
check("what someone who left the group wrote is there", all(send(group, messages(4, "h", left))), True)
check("also in older messages", all(send(group, messages(4, "k", left), forward=False)), True)
check("and they aren't in the group", list(request("GET", f"/_matrix/client/v3/rooms/{group}/joined_members")["joined"]), [bot])

admins = request("POST", "/_matrix/client/v3/createRoom", {
    "preset": "private_chat", "room_version": "11",
    "power_level_content_override": {"events_default": 40, "events": {"m.reaction": 0}, "users": {bot: 9001}},
})["room_id"]
levels = f"/_matrix/client/v3/rooms/{admins}/state/m.room.power_levels"
before = request("GET", levels)
check("what members wrote before only admins might is there", all(send(admins, messages(4, "p", left))), True)
check("also in older messages", all(send(admins, messages(4, "q", left), forward=False)), True)
check("and only admins may write again", request("GET", levels), before)

name = f"quiet{run}"
docker("exec", CONTAINER, "register_new_matrix_user", "-u", name, "-p", run, "--no-admin", "-c", "/data/homeserver.yaml", "http://localhost:8008")
login = {"type": "m.login.password", "identifier": {"type": "m.id.user", "user": name}, "password": run}
me = request("POST", "/_matrix/client/v3/login", login, token="-")["access_token"]
chat = make_room("public_chat")
request("POST", f"/_matrix/client/v3/join/{chat}", {}, anna)
request("POST", f"/_matrix/client/v3/join/{chat}", {}, token=me)
limits = itertools.count(1)


def unread():
    # Synapse answers the same first sync from its cache.
    limit = urllib.parse.quote(json.dumps({"room": {"timeline": {"limit": next(limits)}}}))
    sync = request("GET", f"/_matrix/client/v3/sync?timeout=0&filter={limit}", token=me)
    return sync["rooms"]["join"][chat]["unread_notifications"]["notification_count"]


send(chat, messages(5, "o"))
check("old messages don't notify", unread(), 0)
send(chat, messages(3, "n", since=int(time.time() * 1000) - 60_000))
check("new ones do", unread(), 3)

sys.exit(1 if failures else 0)
