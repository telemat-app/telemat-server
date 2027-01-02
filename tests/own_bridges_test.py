"""Registering bridges on people's own devices: python3 tests/own_bridges_test.py, with the test homeserver of
telemat/scenarios (tabtest-hs) having own_bridges and bridge_login, without a hub needed."""
import json
import subprocess
import time
import urllib.error
import urllib.request

HS = "http://127.0.0.1:8611"


def call(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(HS + path, data, headers, method=method)) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def person(name):
    user = f"{name}{time.time_ns()}"
    subprocess.run(["docker", "exec", "tabtest-hs", "register_new_matrix_user", "-u", user, "-p", "verapass123", "--no-admin",
                    "-c", "/data/homeserver.yaml", "http://localhost:8008"], check=True, capture_output=True)
    login = {"type": "m.login.password", "identifier": {"type": "m.id.user", "user": user}, "password": "verapass123"}
    return call("POST", "/_matrix/client/v3/login", login)[1]


OWN = "/_synapse/client/telemat/own_bridges"
WHOAMI = "/_matrix/client/v3/account/whoami"
vera, max_ = person("vera"), person("max")
token = vera["access_token"]

assert call("GET", OWN)[0] == 401
assert call("GET", OWN, token=token)[1]["bridges"] == []
assert call("POST", OWN, {"network": "nothing"}, token)[0] == 400
_, first = call("POST", OWN, {"network": "telegram"}, token)
assert call("POST", OWN, {"network": "telegram"}, token)[1] == first, "the same one again"

# It may act for its own users, and with its other token for its person, and for nobody else.
ghost = f"@{first['prefix']}1:{first['server_name']}"
register = {"type": "m.login.application_service", "username": ghost[1:].split(":")[0], "inhibit_login": True}
assert call("POST", "/_matrix/client/v3/register", register, first["as_token"])[0] == 200
assert call("GET", f"{WHOAMI}?user_id={ghost}", token=first["as_token"])[0] == 200
assert call("GET", f"{WHOAMI}?user_id={vera['user_id']}", token=first["as_token"])[0] == 403
assert call("GET", f"{WHOAMI}?user_id={vera['user_id']}", token=first["puppet_token"])[1]["user_id"] == vera["user_id"]
for its_token in (first["as_token"], first["puppet_token"]):
    assert call("GET", f"{WHOAMI}?user_id={max_['user_id']}", token=its_token)[0] == 403
    assert call("GET", OWN + f"?user_id={vera['user_id']}", token=its_token)[0] == 403, "an app service isn't a person"

# Nobody else sees it.
assert call("GET", OWN, token=max_["access_token"])[1]["bridges"] == []
assert call("GET", "/_synapse/client/telemat/bridge?bridge=own-telegram&path=/v3/whoami", token=max_["access_token"])[0] == 404
assert call("GET", "/_synapse/client/telemat/bridge?bridge=own-telegram&path=/v3/whoami", token=token)[0] in (502, 503)

# On another device: the one before is no more.
_, second = call("POST", OWN, {"network": "telegram", "reset": True}, token)
assert second["id"] != first["id"]
assert call("GET", WHOAMI, token=first["as_token"])[0] == 401
assert call("GET", WHOAMI, token=second["as_token"])[0] == 200
assert call("POST", OWN + "_remove", {"network": "telegram"}, token)[0] == 200
assert call("GET", WHOAMI, token=second["as_token"])[0] == 401
assert call("GET", OWN, token=token)[1]["bridges"] == []
print("ok")
