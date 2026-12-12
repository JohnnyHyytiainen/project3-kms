# providers.tf
# azurerm översätter resurserna i den här mappen till anrop mot Azures API.
# azapi skickar en resurs i Azures egen form, för inställningar som azurerm saknar.


terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.0"
    }

    # Microsofts provider. Används för Container apps miljön,
    # vars läge (environmentMode) azurerm 5.16 saknar argument för.
    azapi = {
      source  = "Azure/azapi"
      version = "~> 2.14"
    }
  }
}

provider "azurerm" {
  features {}

  # Prenumerationen kommer från terraform.tfvars
  subscription_id = var.subscription_id
}

# Samma prenumeration som azurerm
provider "azapi" {
  subscription_id = var.subscription_id
}
