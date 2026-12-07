# registry.tf
# RESOURCE GROUP (resursgruppen), registret och identiteten som FÅR hämta ur registret

# ===== RESOURCE GROUP =====
resource "azurerm_resource_group" "main" {
  name     = var.resource_group_name
  location = var.location
}

# ===== CONTAINER REGISTRY =====
# Namnet är GLOBALT i hela Azure och får bara ha bokstäver och siffror,
# just därför används suffixet här.
# Inget adminlösenord - apparna hämtar med identiteten nedan.
resource "azurerm_container_registry" "acr" {
  name                = "acrkms${var.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "Basic"
  admin_enabled       = false
}

# ===== IDENTITY =====
# En identitet utan lösen som delas av apparna.
resource "azurerm_user_assigned_identity" "apps" {
  name                = "id-kms-apps"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
}

# ===== ROLE ASSIGNMENT =====
# (Rolltilldelning)
# Identiteten får hämta images ifrån DET HÄR registret och inget mer.
resource "azurerm_role_assignment" "acr_pull" {
  scope                = azurerm_container_registry.acr.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.apps.principal_id
}
