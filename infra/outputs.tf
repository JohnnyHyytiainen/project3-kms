# outputs.tf
# Värden som skrivs ut efter apply och läses igen med terraform output.

# ===== SIDAN =====
# Adressen Azure gav sidan. Öppnas i webbläsaren efter apply
output "frontend_url" {
  description = "Projektets publika adress"
  value       = "https://${azurerm_container_app.frontend.ingress[0].fqdn}"
}
