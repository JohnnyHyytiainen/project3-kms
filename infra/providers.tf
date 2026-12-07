# providers.tf
# azurerm översätter resurserna i den här mappen till anrop mot Azures API.

terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.0"
    }
  }
}

provider "azurerm" {
  features {}

  # Prenumerationen kommer från terraform.tfvars
  subscription_id = var.subscription_id
}
