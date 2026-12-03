"""Build the VPN architecture diagrams (draw.io-style GCP diagrams) as standalone SVGs.

    python3 docs/diagrams/architecture/build_diagram.py

writes, next to this script:
    vpn_runtime.svg       VPN traffic and config retrieval
    vpn_add_device.svg    what one `terraform apply` changes when a device is added
and, if rsvg-convert is installed, 2400px PNGs of both into exports/.

Icons live in ./icons: Google Cloud product icons (official icon set), the
Google Cloud and WireGuard logos, and brand logos from Simple Icons (si_*.svg,
coloured here with each brand's colour). They are embedded as data URIs, so
each SVG has no external references.
"""
import base64
import shutil
import subprocess
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
ICONS = HERE / "icons"
FONT = "Roboto, Helvetica, Arial, sans-serif"
PROJECT = "experiment-476518"

# Simple Icons are single-colour: paint them with the brand colour.
BRAND = {"si_terraform": "#844FBA", "si_debian": "#A81D33", "si_docker": "#2496ED",
         "si_linux": "#222222", "si_apple": "#555555", "si_android": "#34A853"}

WINDOWS = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#0078D4">'
           '<rect x="1" y="1" width="10.5" height="10.5"/><rect x="12.5" y="1" width="10.5" height="10.5"/>'
           '<rect x="1" y="12.5" width="10.5" height="10.5"/><rect x="12.5" y="12.5" width="10.5" height="10.5"/></svg>')


def icon_uri(name):
    if name == "windows":
        svg = WINDOWS
    else:
        svg = (ICONS / f"{name}.svg").read_text()
        if name in BRAND:
            svg = svg.replace("<svg ", f'<svg fill="{BRAND[name]}" ', 1)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


class Diagram:
    def __init__(self, width, height, aria):
        self.w, self.h, self.aria = width, height, aria
        self.parts = []
        self.header()

    def add(self, s):
        self.parts.append(s)

    # --- primitives ---------------------------------------------------------------
    def img(self, name, x, y, size):
        self.add(f'<image href="{icon_uri(name)}" x="{x}" y="{y}" width="{size}" height="{size}"/>')

    def text(self, x, y, s, size=20, fill="#000", weight=400, anchor="start"):
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
                 f'text-anchor="{anchor}">{escape(s)}</text>')

    def header(self):
        self.img("google_cloud_logo", 36, 26, 62)
        self.add(f'<text x="112" y="70" font-size="34" fill="#666"><tspan font-weight="700" fill="#5f6368">'
                 f'Google</tspan> Cloud Platform | Project ID: {PROJECT}</text>')

    # --- shapes -----------------------------------------------------------------------
    def card(self, x, y, w, h, icon, title, subs=(), icon_size=64):
        """White card with drop shadow: icon on the left, title and grey subtitles."""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="#e0e0e0" filter="url(#shadow)"/>')
        self.img(icon, x + 28, y + (h - icon_size) / 2, icon_size)
        lines = [title, *subs]
        top = y + h / 2 - (len(lines) * 29) / 2 + 22
        tx = x + 28 + icon_size + 28
        self.text(tx, top, title, 22)
        for i, s in enumerate(subs, 1):
            self.text(tx, top + i * 29, s, 18, "#9e9e9e")

    def group(self, x, y, w, h, title, logo=None, icon=None, style="blue"):
        """Dashed group box (like draw.io's container), title top-left, logo top-right."""
        fill, stroke, color = {"blue": ("#dae8fc", "#6c8ebf", "#5b77a8"),
                               "grey": ("#f8faf8", "#9e9e9e", "#6b6b6b")}[style]
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" '
                 f'stroke-width="2" stroke-dasharray="12 8"/>')
        tx = x + 16
        if icon:
            self.img(icon, x + 14, y + 12, 34)
            tx = x + 58
        self.text(tx, y + 38, title, 26, color, 700)
        if logo:
            self.img(logo, x + w - 70, y + 10, 56)

    def action(self, x, y, w, h, title, sub, fill="#d5e8d4", stroke="#82b366"):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        self.text(x + w / 2, y + h / 2 - 4, title, 24, anchor="middle")
        self.text(x + w / 2, y + h / 2 + 24, sub, 17, "#555", anchor="middle")

    def arrow(self, d, dashed=False, head=True):
        colour = "#666" if dashed else "#000"
        dash = ' stroke-dasharray="14 10"' if dashed else ""
        marker = f' marker-end="url(#{"ah-grey" if dashed else "ah"})"' if head else ""
        self.add(f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="2"{dash}{marker}/>')

    def label(self, x, y, lines, anchor="middle", size=17, color="#000"):
        """Arrow label on a white background, like draw.io edge labels."""
        lines = [lines] if isinstance(lines, str) else lines
        width = max(len(s) for s in lines) * size * 0.56 + 10
        height = len(lines) * (size + 4) + 6
        left = {"middle": x - width / 2, "start": x - 5, "end": x - width + 5}[anchor]
        self.add(f'<rect x="{left:.0f}" y="{y - height / 2:.0f}" width="{width:.0f}" height="{height:.0f}" fill="#fff"/>')
        first = y - (len(lines) - 1) * (size + 4) / 2 + size * 0.35
        for i, s in enumerate(lines):
            self.text(x, first + i * (size + 4), s, size, color, anchor=anchor)

    def write(self, name):
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" font-family="{FONT}" role="img" aria-label="{escape(self.aria)}">
<defs>
  <filter id="shadow" x="-10%" y="-10%" width="130%" height="140%">
    <feDropShadow dx="3" dy="4" stdDeviation="3" flood-color="#000" flood-opacity="0.22"/>
  </filter>
  <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0 L10 5 L0 10 L3 5 z" fill="#000"/></marker>
  <marker id="ah-grey" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0 L10 5 L0 10 L3 5 z" fill="#666"/></marker>
</defs>
<rect width="{self.w}" height="{self.h}" fill="#f5f5f5"/>
{chr(10).join(self.parts)}
</svg>
'''
        out = HERE / f"{name}.svg"
        out.write_text(svg)
        print(f"wrote {out.name} ({len(svg) // 1024} KB)")
        if shutil.which("rsvg-convert"):
            png = HERE / "exports" / f"{name}.png"
            png.parent.mkdir(exist_ok=True)
            subprocess.run(["rsvg-convert", "-w", "2400", str(out), "-o", str(png)], check=True)
            print(f"wrote exports/{png.name}")


def runtime():
    """1. VPN traffic and config retrieval."""
    d = Diagram(1780, 1130, "Client devices send WireGuard traffic over UDP 51820 through the static IP and "
                "firewall to wg0 on the wg-vpn VM, which NATs it to the internet. Separately, a browser signs "
                "in through Identity-Aware Proxy to the wg-portal Cloud Run service, which reads the signed-in "
                "owner's configs from Secret Manager; the VM uploads those configs.")

    d.group(450, 120, 1030, 410, "wg-vpn-vpc · us-central1", icon="virtual_private_cloud", style="grey")
    d.group(980, 300, 480, 210, "Debian 12", logo="si_debian")
    d.group(980, 890, 480, 200, "Container", logo="si_docker")

    # Client devices, with the platforms the portal has setup guides for
    d.add('<rect x="40" y="200" width="330" height="230" fill="#fff" stroke="#e0e0e0" filter="url(#shadow)"/>')
    d.img("wireguard", 68, 236, 64)
    d.text(160, 258, "Client devices", 22)
    d.text(160, 287, "WireGuard app", 18, "#9e9e9e")
    d.text(160, 316, "+ web browser", 18, "#9e9e9e")
    for i, os_icon in enumerate(["si_linux", "si_apple", "windows", "si_android"]):
        d.img(os_icon, 160 + i * 48, 352, 32)

    d.card(480, 200, 400, 110, "cloud_external_ip_addresses", "wg-vpn-ip", ["External IP · Standard tier"])
    d.card(480, 350, 400, 120, "cloud_firewall_rules", "Firewall rules", ["UDP 51820 from anywhere", "TCP 22 from IAP only"])
    d.card(480, 740, 400, 120, "identity-aware_proxy", "wg-portal", ["Identity-Aware Proxy", "Google sign-in"])

    d.card(1000, 150, 440, 120, "compute_engine", "wg-vpn", ["Compute Engine", "e2-micro · 30 GB pd-standard"])
    d.card(1010, 355, 420, 120, "wireguard", "wg0", ["WireGuard · 10.8.0.1/24", "NAT to the internet"])
    d.card(1000, 560, 440, 120, "secret_manager", "wg-client-<name>", ["Secret Manager", "one config per device"])
    d.card(1000, 740, 440, 120, "cloud_run", "wg-portal", ["Cloud Run Service", "scales to zero"])
    d.card(1010, 945, 420, 110, "python", "main.py", ["Flask · verifies IAP JWT"])

    d.action(1530, 365, 210, 100, "Internet", "sites see the VM's IP")

    # VPN traffic
    d.arrow("M370 255 H475")
    d.arrow("M680 310 V345")
    d.arrow("M880 410 H1005")
    d.arrow("M1220 270 V295")
    d.arrow("M1430 415 H1525")
    # Config retrieval
    d.arrow("M205 430 V800 H475")
    d.arrow("M880 800 H995")
    d.arrow("M1220 500 V555")
    d.arrow("M1380 740 V685")
    d.arrow("M1220 860 V885")

    d.label(425, 255, ["WireGuard", "UDP 51820"])
    d.label(940, 410, "allowed")
    d.label(1478, 415, "NAT")
    d.label(340, 800, ["HTTPS", "sign in"])
    d.label(938, 800, "signed JWT")
    d.label(1232, 530, "uploads configs", anchor="start")
    d.label(1392, 712, "reads own configs", anchor="start")
    d.write("vpn_runtime")


def add_device():
    """2. What one terraform apply changes when a device is added to clients.json."""
    d = Diagram(1580, 960, "The admin machine runs terraform apply, which reads clients.json and then saves state "
                "to Cloud Storage, creates the device's secret in Secret Manager, re-runs the VM's setup over SSH "
                "through Identity-Aware Proxy, deploys the new device list to the Cloud Run portal, and builds the "
                "portal image with Cloud Build into Artifact Registry when its code changed. The VM then generates "
                "the device's keys and uploads its config to Secret Manager.")

    d.group(20, 380, 380, 260, "Your machine", style="grey")
    d.group(1060, 380, 480, 210, "Debian 12", logo="si_debian")

    d.card(40, 440, 340, 170, "si_terraform", "terraform apply", ["reads clients.json", "name · owner · ip"])

    # Fan-out targets (column B)
    d.card(560, 120, 400, 120, "cloud_storage", "Terraform state", ["Cloud Storage", "versioned bucket"])
    d.card(560, 280, 400, 120, "secret_manager", "wg-client-<name>", ["Secret Manager", "created empty"])
    d.card(560, 440, 400, 120, "identity-aware_proxy", "IAP", ["SSH tunnel to the VM", "+ owner's portal access"])
    d.card(560, 600, 400, 120, "cloud_run", "wg-portal", ["Cloud Run Service", "new device list"])
    d.card(560, 780, 400, 120, "cloud_build", "portal image build", ["Cloud Build", "only if portal/ changed"])

    # Column C
    d.card(1080, 445, 440, 120, "compute_engine", "wg-vpn", ["startup script re-run", "keeps existing keys"])
    d.card(1080, 780, 440, 120, "artifact_registry", "wg-portal/portal", ["Artifact Registry"])

    # Fan-out from terraform apply
    d.arrow("M380 525 H430", head=False)
    d.arrow("M430 180 V840", head=False)
    for y in (180, 340, 500, 660, 840):
        d.arrow(f"M430 {y} H555")
    d.label(492, 180, "save state")
    d.label(492, 340, "create secret")
    d.label(492, 500, "SSH")
    d.label(492, 660, "deploy")
    d.label(492, 840, "build")

    # IAP SSH reaches the VM, which generates keys and uploads the config
    d.arrow("M960 505 H1075")
    d.label(1018, 505, "SSH :22")
    d.arrow("M1300 445 V340 H965")
    d.label(1130, 340, "generates keys, uploads config")

    # Build output reaches the portal
    d.arrow("M960 840 H1075")
    d.label(1018, 840, "push")
    d.arrow("M1300 780 V660 H965")
    d.label(1310, 720, "pulls image", anchor="start")
    d.write("vpn_add_device")


if __name__ == "__main__":
    runtime()
    add_device()
