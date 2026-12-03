"""WireGuard config portal.

Runs on Cloud Run behind IAP. Users sign in with Google; the portal shows only
the devices in clients.json whose `owner` matches the signed-in email, and serves
their configs from Secret Manager (written there by the VPN VM).
"""
import io
import json
import os
from functools import wraps

import segno
from flask import Flask, Response, abort, g, render_template, request
from google.api_core import exceptions as gexc
from google.auth.transport import requests as grequests
from google.cloud import secretmanager
from google.oauth2 import id_token

PROJECT_ID = os.environ["PROJECT_ID"]
IAP_AUDIENCE = os.environ["IAP_AUDIENCE"]  # /projects/<num>/locations/<region>/services/<name>
CLIENTS = json.loads(os.environ["CLIENTS_JSON"])  # [{name, owner, ip, secret}]
# Non-secret VPN details for the "fetch" pane: region, host, subnet, dns.
# The endpoint IP is deliberately left out (users have it in their config).
VPN_INFO = json.loads(os.environ.get("VPN_INFO", "{}"))
IAP_CERTS = "https://www.gstatic.com/iap/verify/public_key"
IAP_ISSUER = "https://cloud.google.com/iap"

app = Flask(__name__)
_http = grequests.Request()
_sm = None


def secrets():
    global _sm
    if _sm is None:
        _sm = secretmanager.SecretManagerServiceClient()
    return _sm


def authenticate():
    """Return the signed-in email from the IAP JWT, or None. Never trusts the plain email header."""
    token = request.headers.get("x-goog-iap-jwt-assertion")
    if not token:
        return None
    try:
        claims = id_token.verify_token(token, _http, audience=IAP_AUDIENCE, certs_url=IAP_CERTS)
    except Exception as e:  # bad signature, wrong audience, expired
        app.logger.warning("IAP JWT rejected: %s", e)
        return None
    if claims.get("iss") != IAP_ISSUER or not claims.get("email"):
        return None
    return claims["email"]


def signed_in(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        email = authenticate()
        if not email:
            abort(401)
        g.email = normalise(email)
        return view(*args, **kwargs)

    return wrapper


def normalise(email):
    """Lowercase, and treat @googlemail.com as @gmail.com (same Google account)."""
    email = email.strip().lower()
    return email[: -len("@googlemail.com")] + "@gmail.com" if email.endswith("@googlemail.com") else email


def my_devices():
    return [c for c in CLIENTS if normalise(c["owner"]) == g.email]


def my_device(name):
    for c in my_devices():
        if c["name"] == name:
            return c
    abort(404)  # same response whether it doesn't exist or isn't yours


def read_config(device):
    path = f"projects/{PROJECT_ID}/secrets/{device['secret']}/versions/latest"
    try:
        return secrets().access_secret_version(name=path).payload.data.decode()
    except (gexc.NotFound, gexc.FailedPrecondition):
        return None  # VM hasn't uploaded it yet


@app.after_request
def no_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.get("/")
@signed_in
def index():
    devices = []
    for d in my_devices():
        ready = read_config(d) is not None
        state = "ready" if ready else "pending"
        devices.append({**d, "ready": ready, "state": state})
    counts = {s: sum(d["state"] == s for d in devices) for s in ("ready", "pending")}
    # Selected device for the right-hand pane. Nothing is selected by default, so a
    # QR code (i.e. a private key) is only shown after the user picks a device.
    wanted = request.args.get("d")
    selected = next((d for d in devices if d["name"] == wanted), None)
    os_choice = request.args.get("os")
    if os_choice not in OSES:
        os_choice = detect_os(request.headers.get("User-Agent", ""))
    return render_template(
        "index.html",
        email=g.email,
        devices=devices,
        counts=counts,
        selected=selected,
        info=VPN_INFO,
        oses=OSES,
        os=os_choice,
    )


# Setup guides shown under the selected device, keyed by ?os=.
OSES = {"linux": "Linux", "macos": "macOS", "windows": "Windows", "android": "Android", "ios": "iOS"}


def detect_os(user_agent):
    """Best guess from the User-Agent; the user can switch tabs if it's wrong."""
    ua = user_agent.lower()
    if "android" in ua:
        return "android"
    if "iphone" in ua or "ipad" in ua:
        return "ios"
    if "windows" in ua:
        return "windows"
    if "mac os x" in ua or "macintosh" in ua:
        return "macos"
    return "linux"


@app.get("/device/<name>/conf")
@signed_in
def download(name):
    conf = read_config(my_device(name))
    if conf is None:
        abort(404)
    return Response(conf, mimetype="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="{name}.conf"'})


@app.get("/device/<name>/qr.svg")
@signed_in
def qr(name):
    device = my_device(name)
    conf = read_config(device)
    if conf is None:
        abort(404)
    # Whole-pixel modules (scale=5) plus the standard 4-module quiet zone; a WireGuard
    # config is ~73 modules, so this renders at ~405px. crispEdges stops the browser
    # anti-aliasing module edges (blurry/"pixellated" look) if it's scaled down.
    # The viewBox lets the image shrink on narrow screens instead of being cropped.
    code = segno.make(conf, error="m")
    w, h = code.symbol_size(scale=5, border=4)
    buf = io.BytesIO()
    code.save(buf, kind="svg", scale=5, border=4, light="#fff", xmldecl=False)
    svg = buf.getvalue().decode().replace(
        "<svg ", f'<svg viewBox="0 0 {w} {h}" shape-rendering="crispEdges" ', 1
    )
    return Response(svg, mimetype="image/svg+xml")


@app.get("/healthz")
def healthz():
    return "ok"
