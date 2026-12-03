# Working on the portal locally

The portal is a small Flask app in `portal/`. You can preview and restyle it locally with fake
sign-in and sample devices. No Google sign-in or GCP access is needed.

## The process at a glance

1. **Preview locally.** Run `uv run flask --app dev run --debug` in `portal/` and open <http://127.0.0.1:5000>.
2. **Edit** `templates/index.html` and `static/style.css` (or `main.py`), then refresh to see the change.
3. **Check every state:** ready, still generating, no devices, phone width.
4. **Check the production image** builds and contains no dev files (see [Before deploying](#before-deploying)).
5. **Deploy:** run `terraform -chdir=terraform apply`.
6. **Verify live**, and roll back if something's wrong (see [After deploying](#after-deploying)).

## Run it

```bash
cd portal
uv run flask --app dev run --debug
```

Open <http://127.0.0.1:5000>. With `--debug`, saving a template, stylesheet or Python file reloads the
app. Refresh the browser to see the change.

## Where things are

| File | What it is |
|---|---|
| `portal/templates/index.html` | Page markup (Jinja2) |
| `portal/templates/_setup.html` | Per-OS setup guide under the selected device (Linux, macOS, Windows, Android, iOS). The OS is guessed from the User-Agent; `?os=` overrides it. |
| `portal/static/style.css` | Hyprland/Everforest theme: colour tokens, waybar, window grid, row selection |
| `portal/static/keys.js` | Keyboard selection in the device list (↑/↓, j/k, Esc/q) and the waybar clock |
| `portal/tools/make-logo.sh` | Regenerates the ASCII WireGuard logo in `wgfetch` (not shipped in the image) |
| `portal/main.py` | Routes, IAP sign-in check, Secret Manager reads |
| `portal/dev.py` | Local preview only: fake user, sample devices and configs |

## Layout

The page looks like a Hyprland desktop that fits the browser window: a waybar on top (workspaces, window title, region, ready count, user, local clock), then tiled windows with gaps and rounded corners. `wgfetch` sits above the device list on the left, and the selected device takes the full height on the right. The focused window, the device view when one is selected and the list otherwise, gets Hyprland's gradient border. Each window scrolls on its own, and the page itself doesn't.

| Pane | Shows |
|---|---|
| Left, bottom (devices) | Device list. Click a row (or ↑/↓, j/k) to select it. The URL becomes `?d=<name>`. |
| Right, full height (device view) | The selected device: status, address, download link, QR code. Empty until a device is selected, so no key is shown by default. |
| Left, top (wgfetch) | `wgfetch`: ASCII WireGuard logo plus your email, region, host, tunnel, DNS (no endpoint IP, on purpose) (from the `VPN_INFO` env var set by Terraform) |

Below 820px wide the windows stack (wgfetch, devices, selected device), the page scrolls, and the waybar drops the title, region and user.

## What the preview shows

`dev.py` signs you in as `dev@example.com` and covers every device state:

| Device | State |
|---|---|
| `dev-laptop`, `dev-phone`, `dev-desktop` | Ready: download and QR code |
| `dev-tablet` | Config not generated yet |
| `someone-elses` | Owned by another user. Hidden, and `?d=someone-elses` is ignored |

Open <http://127.0.0.1:5000/?d=dev-phone> to go straight to a QR code.

See the empty state with:

```bash
DEV_EMAIL=nobody@example.com uv run flask --app dev run --debug
```

To try another case, edit `SAMPLE_CLIENTS` in `dev.py`. The configs and keys are fake.

### Design checklist

- **Theme:** always dark, Everforest-style. Colours are tokens on `:root` in `style.css`: gold for
  the user and fetch keys, lime for the host/READY/selection, teal for links, red for errors.
  The "..." animation on pending devices stops when the OS has *reduce motion* on.
- **Phone width:** DevTools device toolbar at about 375px. Most people open the portal on a phone to scan
  the QR code, or download the config on the phone itself.
- **QR code:** it keeps its white background on purpose, because scanners struggle with inverted codes. Scan the preview QR with the WireGuard app to check the size. It imports a fake
  tunnel that won't connect, so delete it afterwards.
- **Long names:** device names can be 32 characters. Check that the card header still wraps cleanly.

### Rules for templates

- Jinja auto-escapes `{{ ... }}`. Never use `|safe` on device names, emails or config contents.
- Keep links relative (`device/...`, `?d=...`) or use `url_for(...)`, so they work behind IAP.
- Don't load external scripts, fonts or images (`keys.js` is served from `static/`). The page shows private keys, so it should make no
  third-party requests. Put assets in `static/`.

## Regenerating the logo

The `wgfetch` logo is rendered from the official WireGuard SVG by the shape-matching engine in the
[asciify](https://github.com/semicolons-dev/asciify) repo, so edges use `_ / " '` and the outline
stays crisp.

```bash
./portal/tools/make-logo.sh            # default: 56 columns, gamma 0.8
./portal/tools/make-logo.sh 48 0.9     # smaller, and a sparser red circle
```

It needs `curl`, `rsvg-convert`, ImageMagick, `uv`, `bun` and an asciify checkout (`ASCIIFY`, default
`~/projects/asciify`). The script rewrites the `<pre class="logo">` block in `templates/index.html`.
The block sits inside `{% raw %}` because the art can contain `{{`. If you change `.logo`'s
`line-height` in `style.css`, update `LINE_HEIGHT` in the script to match.

## Before deploying

Build the production image locally and check it starts and ships no dev files:

```bash
docker build -t wg-portal-check portal
docker run --rm --entrypoint ls wg-portal-check /app   # expect: main.py pyproject.toml static templates uv.lock
docker run --rm -d --name wgp -p 18080:8080 -e PORT=8080 -e PROJECT_ID=x -e IAP_AUDIENCE=x -e CLIENTS_JSON='[]' wg-portal-check
curl -s localhost:18080/healthz              # expect: ok
curl -s -o /dev/null -w '%{http_code}\n' localhost:18080/   # expect: 401 (no IAP token)
docker rm -f wgp && docker rmi wg-portal-check
```

If `ls` shows `dev.py` or `.venv`, fix the Dockerfile or `.dockerignore` before deploying.

## Deploying

```bash
terraform -chdir=terraform apply
```

Terraform hashes `portal/` (ignoring `.venv` and `__pycache__`), rebuilds the image with Cloud Build
when anything changed, and rolls out a new Cloud Run revision.

`dev.py` is never copied into the image: the Dockerfile only copies `main.py`, `templates/` and
`static/`. If you add new app files, add them to the Dockerfile too. Don't add `dev.py`, because it
switches off authentication.

## After deploying

```bash
URL=$(terraform -chdir=terraform output -raw portal_url)
curl -s -o /dev/null -w '%{http_code}\n' "$URL/"   # expect 302 (redirect to Google sign-in)
```

Then open the URL in a browser, sign in, and check your devices, a download and a QR code.

**Logs** (sign-in rejections show up as `IAP JWT rejected: ...`):

```bash
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="wg-portal"' \
  --project experiment-476518 --limit 20 --freshness=1h --format='value(timestamp,severity,textPayload)'
```

**Rolling back.** The fastest way is to send traffic to the previous revision:

```bash
gcloud run revisions list --service wg-portal --region us-central1 --project experiment-476518
gcloud run services update-traffic wg-portal --region us-central1 --project experiment-476518 \
  --to-revisions <PREVIOUS_REVISION>=100
```

That's a stopgap: Terraform puts traffic back on the latest revision at the next apply. To roll back
properly, revert the change in `portal/` and run `terraform -chdir=terraform apply`.

## Dependencies

```bash
cd portal
uv add <package>     # updates pyproject.toml and uv.lock
uv lock --upgrade    # bump within the version ranges
```

The image installs with `uv sync --locked`, so commit `uv.lock` together with `pyproject.toml`.
