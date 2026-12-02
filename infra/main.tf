terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

provider "azurerm" {
  features {}
}

variable "resource_group_name" {
  type = string
}

# Política del WAF (firewall de aplicaciones web) de Azure Front Door.
# Todavía falta asociarla a un endpoint de Front Door para que empiece a filtrar tráfico.
resource "azurerm_cdn_frontdoor_firewall_policy" "portal" {
  name                = "portalwaf"
  resource_group_name = var.resource_group_name
  sku_name            = "Premium_AzureFrontDoor"
  # Prevention: bloquea. La alternativa, Detection, solo registra sin bloquear.
  mode = "Prevention"

  # Regla propia: ninguna petición desde Internet debe llegar a /v1/internal.
  # Esas rutas son solo para las Azure Functions, que entran por la red privada.
  # Las reglas propias se evalúan antes que las administradas (priority = 1).
  custom_rule {
    name     = "BlockInternalRoutes"
    priority = 1
    type     = "MatchRule"
    action   = "Block"

    match_condition {
      match_variable = "RequestUri"
      operator       = "Contains"
      match_values   = ["/v1/internal"]
      # Pasa la ruta a minúsculas antes de comparar, para que /V1/Internal no eluda la regla.
      transforms = ["Lowercase"]
    }
  }

  # Reglas administradas por Microsoft (OWASP): detectan inyección SQL, XSS y otros ataques comunes.
  managed_rule {
    type    = "Microsoft_DefaultRuleSet"
    version = "2.1"
    action  = "Block"
  }
}
