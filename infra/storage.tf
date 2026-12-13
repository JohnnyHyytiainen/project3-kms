# Storage.tf 
# Lagringen för vectorDB(Chromas index). 
# Ett lagringskonto och en filresurs i kontot,
# det här är kopplingen som gör filresursen synlig för container apps miljön


# ====== LAGRINGSKONTOT ======
# Unikt namn i hela Azure och små characters + siffror.
# Därför används samma suffix-mönster som i registry.tf
# LRS = 3x kopior i samma datacenter på billigaste nivån
resource "azurerm_storage_account" "main" {
  name                     = "stkms${var.suffix}"
  resource_group_name      = azurerm_resource_group.main.name
  location                 = azurerm_resource_group.main.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
}

# ====== FILRESURSEN =====
# Motsvarar min chroma_data volume i docker-compose.yml
# quota == ett tag i Gig. Azure tar betalt för det som LAGRAS
resource "azurerm_storage_share" "chroma" {
  name               = "chroma-data"
  storage_account_id = azurerm_storage_account.main.id
  quota              = 5
}

# ====== KOPPLINGEN TILL SJÄLVA MILJÖN ======
# Registrerar file resource i container apps environment under 
# namnet chroma-data. chroma.tf ska montera den via det namnet
# mitt kontos nyckel ger miljön rätt att läsa och skriva i file resource
resource "azurerm_container_app_environment_storage" "chroma" {
  name                         = "chroma-data"
  container_app_environment_id = azapi_resource.environment.id
  account_name                 = azurerm_storage_account.main.name
  share_name                   = azurerm_storage_share.chroma.name
  access_key                   = azurerm_storage_account.main.primary_access_key
  access_mode                  = "ReadWrite"
}
