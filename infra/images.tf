# images.tf
# Kräver att Docker Desktop är igång och att du är inloggad med az login.

# ===== SIDANS IMAGE =====
# input = imagens fulla namn, som frontend.tf läser som output
# En ny image_tag ger ett nytt bygge och en ny push
resource "terraform_data" "frontend_image" {
  input            = "${azurerm_container_registry.acr.login_server}/kms-frontend:${var.image_tag}"
  triggers_replace = var.image_tag

  # Körs från infra/ därför ../frontend som byggkontext
  provisioner "local-exec" {
    command = "az acr login --name ${azurerm_container_registry.acr.name} && docker build -t ${self.input} ../frontend && docker push ${self.input}"
  }
  # Ett nytt eller ett uppdaterat register ska få en ny build och push av imagen
  lifecycle {
    replace_triggered_by = [azurerm_container_registry.acr]
  }
}

# ====== API IMAGE ======
# liknande mönster som frontendens image
resource "terraform_data" "api_image" {
  input            = "${azurerm_container_registry.acr.login_server}/kms-api:${var.image_tag}"
  triggers_replace = var.image_tag

  # Körs från infra/ folder, därför används .. som byggkontext, roten med Dockerfile och .dockerignore
  provisioner "local-exec" {
    command = "az acr login --name ${azurerm_container_registry.acr.name} && docker build -t ${self.input} .. && docker push ${self.input}"
  }
  # Nytt eller uppdaterat register ska få ny build + push av nya imagen
  lifecycle {
    replace_triggered_by = [azurerm_container_registry.acr]
  }
}
