# Database.tf
# Postgres som managed resource(hanterad tjänst).
# Azure kör databasen och äger disken så att rows i DB finns kvar
# även när docker containers stoppas och startas om lokalt.

# ===== SERVERN =====
# Namnet blir själva adressen, och är unikt för hela Azure. Därför används
# samma mönster med suffix som i registry.tf
# <NAME>.postgres.database.azure.com
resource "azurerm_postgresql_flexible_server" "main" {
  name                = "psql-kms-${var.suffix}-${var.postgres_location}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.postgres_location

  # Samma Postgres version jag använder i docker-compose.yml
  version = "18"

  # Minsta storkelen möjligt, student acc erbjuder 750h + 32gb gratis
  sku_name   = var.postgres_sku
  storage_mb = 32768

  # Samma användare som i docker-compose.yml. Lösen är mmolnets egna ur .tfvars
  administrator_login    = "kms_user"
  administrator_password = var.app_env["DB_PASSWORD"]
  # Azure väljer zonen när servern skapas, och Terraform lämnar den valda zonen orörd
  lifecycle {
    ignore_changes = [zone]
  }
}

# ===== DATABASEN =====
# Samma namn som i POSTGRES_DB i Compose.
resource "azurerm_postgresql_flexible_server_database" "kms" {
  name      = "kms_db"
  server_id = azurerm_postgresql_flexible_server.main.id
}

# ====== BRANDVÄGGEN ======
# Servern ska stänga all trafik som standard, regeln är:
# 0.0.0.0 till 0.0.0.0 öppnar för de services som körs i Azure som t.ex
# Container apparna. Password skyddar servern mot resten.
resource "azurerm_postgresql_flexible_server_firewall_rule" "azure_services" {
  name             = "allow-azure-services"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}
