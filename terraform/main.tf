locals {
  clients = jsondecode(file("${path.module}/${var.clients_file}")).clients

  # One line per client for the startup script: "<name> <ip>". Keys are always
  # generated on the VM; clients.json never carries key material.
  client_lines = join("\n", [for c in local.clients : "${c.name} ${c.ip}"])

  client_errors = concat(
    [for c in local.clients : "invalid name '${c.name}' (use ^[a-z0-9-]{1,32}$)" if !can(regex("^[a-z0-9-]{1,32}$", c.name))],
    [for c in local.clients : "${c.name}: owner must be the user's Google account email" if !can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", try(c.owner, "")))],
    [for c in local.clients : "${c.name}: ip ${c.ip} must be .2-.254 inside ${var.wg_subnet}" if try(cidrhost(var.wg_subnet, tonumber(split(".", c.ip)[3])) != c.ip || tonumber(split(".", c.ip)[3]) < 2 || tonumber(split(".", c.ip)[3]) > 254, true)],
    [for c in local.clients : "${c.name}: public_key is not supported (keys are generated on the VM)" if can(c.public_key)],
    length(distinct([for c in local.clients : c.name])) != length(local.clients) ? ["duplicate client names"] : [],
    length(distinct([for c in local.clients : c.ip])) != length(local.clients) ? ["duplicate client IPs"] : [],
  )

  services = [
    "compute.googleapis.com",
    "iap.googleapis.com",
  ]
}

resource "google_project_service" "services" {
  for_each           = toset(local.services)
  service            = each.value
  disable_on_destroy = false
}

# ---------------------------------------------------------------------------
# Network
# ---------------------------------------------------------------------------

resource "google_compute_network" "vpn" {
  name                    = "${var.name}-vpc"
  auto_create_subnetworks = false
  depends_on              = [google_project_service.services]
}

resource "google_compute_subnetwork" "vpn" {
  name          = "${var.name}-subnet"
  network       = google_compute_network.vpn.id
  region        = var.region
  ip_cidr_range = "10.10.0.0/28"
}

resource "google_compute_firewall" "wireguard" {
  name          = "${var.name}-allow-wireguard"
  network       = google_compute_network.vpn.id
  direction     = "INGRESS"
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["wireguard"]

  allow {
    protocol = "udp"
    ports    = [tostring(var.wg_port)]
  }
}

resource "google_compute_firewall" "ssh" {
  name          = "${var.name}-allow-ssh"
  network       = google_compute_network.vpn.id
  direction     = "INGRESS"
  source_ranges = var.ssh_source_ranges
  target_tags   = ["wireguard"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# Static public IP — this is the IP your traffic exits from.
resource "google_compute_address" "vpn" {
  name         = "${var.name}-ip"
  region       = var.region
  address_type = "EXTERNAL"
  network_tier = "STANDARD"
  depends_on   = [google_project_service.services]
}

# ---------------------------------------------------------------------------
# VM
# ---------------------------------------------------------------------------

resource "google_service_account" "vpn" {
  account_id   = "${var.name}-sa"
  display_name = "WireGuard VPN VM"
}

resource "google_project_iam_member" "vpn_logging" {
  for_each = toset(["roles/logging.logWriter", "roles/monitoring.metricWriter"])
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.vpn.email}"
}

resource "google_compute_instance" "vpn" {
  name         = var.name
  machine_type = var.machine_type
  zone         = var.zone
  tags         = ["wireguard"]

  boot_disk {
    initialize_params {
      image = "debian-cloud/debian-12"
      size  = 30 # free tier covers 30GB standard PD
      type  = "pd-standard"
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.vpn.id
    access_config {
      nat_ip       = google_compute_address.vpn.address
      network_tier = "STANDARD"
    }
  }

  metadata = {
    enable-oslogin = "TRUE"
    startup-script = templatefile("${path.module}/startup.sh.tftpl", {
      wg_port    = var.wg_port
      wg_subnet  = var.wg_subnet
      public_ip  = google_compute_address.vpn.address
      client_dns = join(", ", var.client_dns)
      clients    = local.client_lines
      project_id = var.project_id
    })
  }

  service_account {
    email  = google_service_account.vpn.email
    scopes = ["cloud-platform"]
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  scheduling {
    automatic_restart   = true
    on_host_maintenance = "MIGRATE"
  }

  allow_stopping_for_update = true

  lifecycle {
    precondition {
      condition     = length(local.client_errors) == 0
      error_message = "Invalid ${var.clients_file}:\n  - ${join("\n  - ", local.client_errors)}"
    }
  }
}

# Metadata changes don't reboot the VM, so re-run the startup script over IAP
# SSH whenever the rendered script (i.e. clients.json) changes.
resource "terraform_data" "sync_clients" {
  triggers_replace = sha256(google_compute_instance.vpn.metadata["startup-script"])

  # Secrets must exist (and be writable) before the VM uploads configs to them.
  depends_on = [google_secret_manager_secret_iam_member.vm_writes]

  provisioner "local-exec" {
    interpreter = ["bash", "-c"]
    command     = <<-EOT
      set -euo pipefail
      for attempt in $(seq 1 20); do
        if gcloud compute ssh ${google_compute_instance.vpn.name} --project ${var.project_id} --zone ${var.zone} \
             --tunnel-through-iap --quiet --command \
             'while systemctl is-active --quiet google-startup-scripts.service; do sleep 5; done; sudo google_metadata_script_runner startup'; then
          exit 0
        fi
        echo "SSH not ready, retrying ($attempt/20)..."; sleep 15
      done
      exit 1
    EOT
  }
}
