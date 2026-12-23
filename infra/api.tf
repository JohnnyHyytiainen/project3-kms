# api.tf
# API't som container app i SAMMA miljö som sidan och ChromaDB
# Värden som hör till resources i infra/ kopplas till resurserna,
# de värden ur .env kommer från app_env i tfvars

# ====== API't ======
resource "azurerm_container_app" "api" {
  name                         = "ca-kms-api"
  container_app_environment_id = azapi_resource.environment.id
  resource_group_name          = azurerm_resource_group.main.name
  revision_mode                = "Single"
  # Appen körs i miljöns consumption profil
  workload_profile_name = "Consumption"

  # resursen dependar på
  depends_on = [azurerm_role_assignment.acr_pull]

  # Samma identity som sidan, den som redan får hämta ur registret
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.apps.id]
  }

  registry {
    server   = azurerm_container_registry.acr.login_server
    identity = azurerm_user_assigned_identity.apps.id
  }

  # ====== SECRETS ======
  # Sparas i container appen och når container som env variable
  secret {
    name  = "kms-api-key"
    value = var.app_env["KMS_API_KEY"]
  }
  secret {
    name  = "db-password"
    value = var.app_env["DB_PASSWORD"]
  }
  secret {
    name  = "grunden-api-key"
    value = var.app_env["GRUNDEN_API_KEY"]
  }
  secret {
    name  = "answer-api-key"
    value = var.app_env["ANSWER_API_KEY"]
  }
  secret {
    name  = "logfire-token"
    value = var.app_env["LOGFIRE_TOKEN"]
  }


  # Publik HTTPS adress. HTTP skickas vidare till HTTPS,
  # standardvärdet för allow_insecure_connections
  ingress {
    external_enabled = true
    target_port      = 8000

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    # min 1 = en replik kör alltid, avstämningen körs inifrån den
    min_replicas = 1
    max_replicas = 1

    container {
      name   = "api"
      image  = terraform_data.api_image.output
      cpu    = 0.5
      memory = "1Gi"

      # ===== POSTGRES =====
      # Kopplade till resurserna i database.tf scriptet
      env {
        name  = "DB_HOST"
        value = azurerm_postgresql_flexible_server.main.fqdn
      }
      env {
        name  = "DB_PORT"
        value = "5432"
      }
      env {
        name  = "DB_USER"
        value = azurerm_postgresql_flexible_server.main.administrator_login
      }
      env {
        name  = "DB_NAME"
        value = azurerm_postgresql_flexible_server_database.kms.name
      }
      env {
        name        = "DB_PASSWORD"
        secret_name = "db-password"
      }

      # ===== CHROMA =====
      # Chromas namn i miljön, port 80 enligt ingressen i chroma.tf scriptet
      env {
        name  = "CHROMA_HOST"
        value = azurerm_container_app.chroma.name
      }
      env {
        name  = "CHROMA_PORT"
        value = "80"
      }

      # ===== MODELLERNA =====
      env {
        name        = "GRUNDEN_API_KEY"
        secret_name = "grunden-api-key"
      }
      env {
        name  = "ANSWER_BASE_URL"
        value = var.app_env["ANSWER_BASE_URL"]
      }
      env {
        name  = "ANSWER_MODEL"
        value = var.app_env["ANSWER_MODEL"]
      }
      env {
        name        = "ANSWER_API_KEY"
        secret_name = "answer-api-key"
      }

      # ===== APIs NYCKEL OCH LOGFIRE =====
      env {
        name        = "KMS_API_KEY"
        secret_name = "kms-api-key"
      }
      env {
        name        = "LOGFIRE_TOKEN"
        secret_name = "logfire-token"
      }

      # ===== ÖVERVAKNINGEN =====
      # Azure anropar /health var 10:e sekund. Tre missade svar i rad startar om containern.
      # De första 60 sekunderna är till för starten, då lifespan läser Chroma och Grunden
      liveness_probe {
        transport               = "HTTP"
        port                    = 8000
        path                    = "/health"
        initial_delay           = 60
        interval_seconds        = 10
        timeout                 = 5
        failure_count_threshold = 3
      }

      # Containern får trafik först när /health svarar, även en ny version från CD
      readiness_probe {
        transport               = "HTTP"
        port                    = 8000
        path                    = "/health"
        interval_seconds        = 10
        timeout                 = 5
        failure_count_threshold = 3
      }
    }
  }
  # Terraform sätter imagen när appen skapas. Därefter byter CD den vid varje push till main
  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }
}
