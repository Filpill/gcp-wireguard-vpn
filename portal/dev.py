"""Local preview of the portal, for working on the design.

    cd portal
    uv run flask --app dev run --debug          # http://127.0.0.1:5000

- No Google sign-in: you're signed in as DEV_EMAIL (default dev@example.com).
  Try DEV_EMAIL=nobody@example.com to see the "no devices" page.
- No GCP: sample devices and fake configs below. Covers every card state:
  ready and still generating.
- --debug reloads on changes to templates/, static/ and Python files.

This file is never copied into the container image (see Dockerfile), so it
can't switch off authentication in production.
"""
import json
import os

DEV_EMAIL = os.environ.get("DEV_EMAIL", "dev@example.com")

SAMPLE_CLIENTS = [
    {"name": "dev-laptop", "owner": "dev@example.com", "ip": "10.8.0.2", "secret": "ready"},
    {"name": "dev-phone", "owner": "dev@example.com", "ip": "10.8.0.3", "secret": "ready"},
    {"name": "dev-desktop", "owner": "dev@example.com", "ip": "10.8.0.4", "secret": "ready"},
    {"name": "dev-tablet", "owner": "dev@example.com", "ip": "10.8.0.5", "secret": "pending"},
    {"name": "someone-elses", "owner": "other@example.com", "ip": "10.8.0.6", "secret": "ready"},
]

os.environ.setdefault("PROJECT_ID", "local-dev")
os.environ.setdefault("IAP_AUDIENCE", "local-dev")
os.environ["CLIENTS_JSON"] = json.dumps(SAMPLE_CLIENTS)
os.environ["VPN_INFO"] = json.dumps({
    "region": "us-central1",
    "host": "wg-vpn (e2-micro)",
    "subnet": "10.8.0.0/24",
    "dns": "1.1.1.1, 1.0.0.1",
})

import main  # noqa: E402  (needs the env vars above)

FAKE_KEY = "x" * 43 + "="


def fake_config(device):
    if device["secret"] == "pending":
        return None
    private = FAKE_KEY
    return f"""[Interface]
PrivateKey = {private}
Address = {device['ip']}/32, fd08:8::{device['ip'].rsplit('.', 1)[1]}/128
DNS = 1.1.1.1, 1.0.0.1
MTU = 1380

[Peer]
PublicKey = {FAKE_KEY}
PresharedKey = {FAKE_KEY}
Endpoint = 203.0.113.10:51820
AllowedIPs = 0.0.0.0/0, ::/0
PersistentKeepalive = 25
"""


main.authenticate = lambda: DEV_EMAIL
main.read_config = fake_config
main.app.config["TEMPLATES_AUTO_RELOAD"] = True

app = main.app
