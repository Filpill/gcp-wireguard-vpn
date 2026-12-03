output "vpn_public_ip" {
  description = "Public IP (VPN endpoint and exit IP)."
  value       = google_compute_address.vpn.address
}

output "endpoint" {
  value = "${google_compute_address.vpn.address}:${var.wg_port}"
}

output "instance_name" {
  value = google_compute_instance.vpn.name
}

output "zone" {
  value = var.zone
}

output "get_client_config" {
  description = "Example command to fetch a client config."
  value       = "./scripts/get-client-config.sh ${local.clients[0].name}"
}

output "project_id" {
  value = var.project_id
}

output "clients" {
  description = "Configured clients and their tunnel IPs."
  value       = { for c in local.clients : c.name => "${c.ip} (${try(c.owner, "?")})" }
}

output "portal_url" {
  description = "SSO config portal (sign in with the Google account in clients.json)."
  value       = google_cloud_run_v2_service.portal.uri
}
