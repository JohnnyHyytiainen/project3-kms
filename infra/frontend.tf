
# frontend.tf
# Miljön som container apparna körs i och frontends frågesida är en av dom

# ===== CONTAINER APPS-MILJÖN =====
# Skapas med azapi som sätter miljöns läge.
# WorkloadProfiles ger stöd för Azure Files och för appar som anropar varandra med namn
resource "azapi_resource" "environment" {
  type      = "Microsoft.App/managedEnvironments@2026-07-01"
  name      = "cae-kms"
  parent_id = azurerm_resource_group.main.id
  location  = azurerm_resource_group.main.location

  body = {
    properties = {
      environmentMode = "WorkloadProfiles"

      # Consumption: apparna debiteras per sekund
      workloadProfiles = [
        {
          name                = "Consumption"
          workloadProfileType = "Consumption"
        }
      ]
    }
  }
}

# ===== SIDAN =====
resource "azurerm_container_app" "frontend" {
  name                         = "ca-kms-frontend"
  container_app_environment_id = azapi_resource.environment.id
  resource_group_name          = azurerm_resource_group.main.name
  revision_mode                = "Single"
  # Appen körs i miljöns Consumption-profil
  workload_profile_name = "Consumption"

  depends_on = [azurerm_role_assignment.acr_pull]

  # Identiteten från registry.tf, den som får hämta ur registret
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.apps.id]
  }

  registry {
    server   = azurerm_container_registry.acr.login_server
    identity = azurerm_user_assigned_identity.apps.id
  }

  # Nyckeln sparas som hemlighet i container appen
  secret {
    name  = "kms-api-key"
    value = var.app_env["KMS_API_KEY"]
  }

  # Publik HTTPS-adress, trafiken går vidare till Streamlits port
  ingress {
    external_enabled = true
    target_port      = 8501

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    # 0 = sidan stängs av när ingen använder den, första besöket väcker den
    # 1 = en replica kör alltid så att första besöket ska svara direkt
    min_replicas = 1
    max_replicas = 1

    container {
      name   = "frontend"
      image  = terraform_data.frontend_image.output
      cpu    = 0.5
      memory = "1Gi"

      # API'ts publika HTTPS-adress, kopplad till container appen i api.tf
      env {
        name  = "KMS_API_URL"
        value = "https://${azurerm_container_app.api.ingress[0].fqdn}"
      }

      # Värdet hämtas ur hemligheten ovan
      env {
        name        = "KMS_API_KEY"
        secret_name = "kms-api-key"
      }
    }
  }
  # Terraform sätter imagen när appen skapas. Därefter byter CD den vid varje push till main
  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}
