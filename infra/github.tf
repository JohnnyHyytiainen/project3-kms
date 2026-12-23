# github.tf
# Identiteten som CD-jobbet i GitHub Actions loggar in med, utan sparat lösenord

# ===== IDENTITY =====
# Egen identitet för CD. id-kms-apps tillhör apparna och får bara hämta images
resource "azurerm_user_assigned_identity" "github" {
  name                = "id-kms-github"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
}

# ===== FEDERATED CREDENTIAL =====
# Azure litar på intyg från GitHub, för det här repot och grenen main
resource "azurerm_federated_identity_credential" "github_main" {
  name                      = "github-main"
  user_assigned_identity_id = azurerm_user_assigned_identity.github.id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = "repo:JohnnyHyytiainen/project3-kms:ref:refs/heads/main"
}

# ===== ROLE ASSIGNMENT =====
# Contributor på rg-kms: CD får pusha images och byta image i apparna där
resource "azurerm_role_assignment" "github_contributor" {
  scope                = azurerm_resource_group.main.id
  role_definition_name = "Contributor"
  principal_id         = azurerm_user_assigned_identity.github.principal_id
}
