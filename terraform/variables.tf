variable "project_id" {
  type    = string
  default = "experiment-476518"
}

variable "region" {
  description = "Must be us-west1, us-central1 or us-east1 for the e2-micro free tier."
  type        = string
  default     = "us-central1"
}

variable "zone" {
  type    = string
  default = "us-central1-a"
}

variable "name" {
  description = "Name prefix for all resources."
  type        = string
  default     = "wg-vpn"
}

variable "machine_type" {
  type    = string
  default = "e2-micro"
}

variable "wg_port" {
  type    = number
  default = 51820
}

variable "wg_subnet" {
  description = "Tunnel address space. Server takes .1, clients get .2, .3, ..."
  type        = string
  default     = "10.8.0.0/24"

  validation {
    condition     = can(regex("^\\d+\\.\\d+\\.\\d+\\.0/24$", var.wg_subnet))
    error_message = "wg_subnet must be a /24 ending in .0 (e.g. 10.8.0.0/24)."
  }
}

variable "client_dns" {
  description = "DNS servers pushed to clients."
  type        = list(string)
  default     = ["1.1.1.1", "1.0.0.1"]
}

variable "clients_file" {
  description = "JSON file listing WireGuard clients. See README for the format."
  type        = string
  default     = "clients.json"
}

variable "ssh_source_ranges" {
  description = "Who may SSH to the VM. Default is Google's IAP range only (use gcloud --tunnel-through-iap)."
  type        = list(string)
  default     = ["35.235.240.0/20"]
}

variable "portal_name" {
  description = "Cloud Run service name for the SSO config portal."
  type        = string
  default     = "wg-portal"
}

variable "iap_oauth_client_id" {
  description = <<-EOT
    OAuth client ID for the portal's Google sign-in (IAP). Its secret is read from
    Secret Manager secret `<portal_name>-oauth-client-secret`, which must have a
    version before this is set. Leave empty to deploy without sign-in configured.
  EOT
  type        = string
  default     = ""
}
