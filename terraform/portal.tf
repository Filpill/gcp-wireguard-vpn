# ---------------------------------------------------------------------------
# SSO config portal: Cloud Run behind IAP (Google sign-in). Each user only sees
# devices in clients.json whose `owner` is their email. Configs are uploaded to
# Secret Manager by the VPN VM; the portal reads them from there.
# ---------------------------------------------------------------------------

data "google_project" "this" {}

locals {
  portal_services = [
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
  ]

  client_secret_ids = { for c in local.clients : c.name => "wg-client-${c.name}" }
  # @googlemail.com and @gmail.com are the same account; IAM uses @gmail.com.
  owners = toset([for c in local.clients : replace(lower(c.owner), "/@googlemail\\.com$/", "@gmail.com")])

  portal_src_hash = substr(sha256(join("", [
    for f in sort(fileset("${path.module}/../portal", "**")) : filesha256("${path.module}/../portal/${f}")
    if !startswith(f, ".venv/") && !strcontains(f, "__pycache__")
  ])), 0, 16)
  portal_image = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.portal.repository_id}/portal:${local.portal_src_hash}"
}

resource "google_project_service" "portal" {
  for_each           = toset(local.portal_services)
  service            = each.value
  disable_on_destroy = false
}

# --- Secrets: one per device, written by the VM, read by the portal ----------

resource "google_secret_manager_secret" "client" {
  for_each  = local.client_secret_ids
  secret_id = each.value

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  depends_on = [google_project_service.portal]
}

resource "google_secret_manager_secret_iam_member" "vm_writes" {
  for_each  = google_secret_manager_secret.client
  secret_id = each.value.id
  role      = "roles/secretmanager.secretVersionManager"
  member    = "serviceAccount:${google_service_account.vpn.email}"
}

resource "google_secret_manager_secret_iam_member" "portal_reads" {
  for_each  = google_secret_manager_secret.client
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.portal.email}"
}

# --- Image -----------------------------------------------------------------

resource "google_artifact_registry_repository" "portal" {
  repository_id = var.portal_name
  location      = var.region
  format        = "DOCKER"

  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 3
    }
  }
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition {
      tag_state = "ANY"
    }
  }

  depends_on = [google_project_service.portal]
}

# Builds ../portal with Cloud Build whenever its source changes.
resource "terraform_data" "portal_image" {
  triggers_replace = local.portal_image

  provisioner "local-exec" {
    command = "gcloud builds submit ${path.module}/../portal --project ${var.project_id} --region ${var.region} --tag ${local.portal_image} --quiet"
  }

  depends_on = [google_artifact_registry_repository.portal, google_project_service.portal]
}

# --- Cloud Run service -------------------------------------------------------

resource "google_service_account" "portal" {
  account_id   = "${var.portal_name}-sa"
  display_name = "WireGuard config portal"
}

resource "google_cloud_run_v2_service" "portal" {
  name                = var.portal_name
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  iap_enabled         = true
  deletion_protection = false

  template {
    service_account = google_service_account.portal.email

    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    containers {
      image = local.portal_image

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }

      env {
        name  = "PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "IAP_AUDIENCE"
        value = "/projects/${data.google_project.this.number}/locations/${var.region}/services/${var.portal_name}"
      }
      env {
        name = "CLIENTS_JSON"
        value = jsonencode([for c in local.clients : {
          name   = c.name
          owner  = lower(c.owner)
          ip     = c.ip
          secret = local.client_secret_ids[c.name]
        }])
      }

      # Non-secret details shown in the portal's "fetch" pane. The endpoint IP is
      # left out on purpose: it adds nothing (it's in every config) and screenshots
      # of the page would tie it to "WireGuard server on port 51820".
      env {
        name = "VPN_INFO"
        value = jsonencode({
          region = var.region
          host   = "${google_compute_instance.vpn.name} (${var.machine_type})"
          subnet = var.wg_subnet
          dns    = join(", ", var.client_dns)
        })
      }

      startup_probe {
        http_get {
          path = "/healthz"
        }
      }
    }
  }

  depends_on = [terraform_data.portal_image, google_secret_manager_secret_iam_member.portal_reads]
}

# --- IAP ---------------------------------------------------------------------

resource "google_project_service_identity" "iap" {
  provider   = google-beta
  service    = "iap.googleapis.com"
  depends_on = [google_project_service.services]
}

# IAP calls the service with its own identity.
resource "google_cloud_run_v2_service_iam_member" "iap_invoker" {
  name     = google_cloud_run_v2_service.portal.name
  location = var.region
  role     = "roles/run.invoker"
  member   = google_project_service_identity.iap.member
}

# Every device owner may sign in; the app limits them to their own devices.
resource "google_iap_web_cloud_run_service_iam_member" "owners" {
  for_each               = local.owners
  cloud_run_service_name = google_cloud_run_v2_service.portal.name
  location               = var.region
  role                   = "roles/iap.httpsResourceAccessor"
  member                 = "user:${each.value}"
}

# OAuth client secret for IAP sign-in. Terraform creates the empty secret; add
# the value yourself (see README) so it never sits in a file or in this repo.
resource "google_secret_manager_secret" "iap_oauth_client_secret" {
  secret_id = "${var.portal_name}-oauth-client-secret"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  depends_on = [google_project_service.portal]
}

data "google_secret_manager_secret_version_access" "iap_oauth_client_secret" {
  count  = var.iap_oauth_client_id != "" ? 1 : 0
  secret = google_secret_manager_secret.iap_oauth_client_secret.id
}

resource "google_iap_settings" "portal" {
  count = var.iap_oauth_client_id != "" ? 1 : 0
  name  = "projects/${data.google_project.this.number}/iap_web/cloud_run-${var.region}/services/${google_cloud_run_v2_service.portal.name}"

  access_settings {
    oauth_settings {
      client_id     = var.iap_oauth_client_id
      client_secret = data.google_secret_manager_secret_version_access.iap_oauth_client_secret[0].secret_data
    }
  }
}
