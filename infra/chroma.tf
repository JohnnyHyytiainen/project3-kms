# chroma.tf
# Chroma som container app i samma miljö som sidan.
# Chroma innehåller indexet på filresursen från storage.tf.
# Exakt samma tanke och image som storage och image som i docker-compose.yml

# ====== CHROMA =====
resource "azurerm_container_app" "chroma" {
  name                         = "ca-kms-chroma"
  container_app_environment_id = azapi_resource.environment.id
  resource_group_name          = azurerm_resource_group.main.name
  revision_mode                = "Single"
  # Appen körs i miljöns Consumption-profil
  workload_profile_name = "Consumption"

  # Endast appar i miljön når Chroma på http://ca-kms-chroma på port 80.
  # Ingessen re-routar trafiken vidare till Chromas port 8000
  # allow_insecure_connections tar emot vanlig HTTP inne i miljön,
  # Samma protokoll som embed.py använder med chromadb.HttpClient
  ingress {
    external_enabled           = false
    target_port                = 8000
    allow_insecure_connections = true

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    # min 1 == Chroma står ALLTID på, som en DB gör.
    # max 1 == En enda process skriver i SQLite filen.
    min_replicas = 1
    max_replicas = 1

    # Filresursen som storage.tf registrerade i miljön
    # nobrl håller SQLite filens lås inne i containern så att
    # Chroma kan skriva på Azure Files
    volume {
      name          = "chroma-data"
      storage_name  = azurerm_container_app_environment_storage.chroma.name
      storage_type  = "AzureFile"
      mount_options = "nobrl"
    }

    container {
      name   = "chroma"
      image  = "docker.io/chromadb/chroma:1.5.9"
      cpu    = 0.5
      memory = "1Gi"

      # Samma sökväg som chroma_data volume i compose använder
      # chroma 1.x sparar i /data
      volume_mounts {
        name = "chroma-data"
        path = "/data"
      }
    }
  }
}
