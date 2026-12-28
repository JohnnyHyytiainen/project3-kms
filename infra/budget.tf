# budget.tf
# Budget för hela prenumerationen med två larm via mail som skickas till skolmailen
# Budgeten larmar, krediten själv är det enda som stoppar.
# Out of funds == shut down

# ===== BUDGET =====
resource "azurerm_consumption_budget_subscription" "main" {
  name            = "budget-kms"
  subscription_id = "/subscriptions/${var.subscription_id}"

  # Kontots valuta, kronor(sverige) för Azure for Students
  amount     = 250
  time_grain = "Monthly"

  # Första dagen i månaden då apply körs
  time_period {
    start_date = "2026-12-01T00:00:00Z"
  }

  # Larm 1: 50 % av beloppet är förbrukat
  # threshold = 50 innebär 50% av budgeten, inte 50kr
  notification {
    operator       = "GreaterThanOrEqualTo"
    threshold      = 50
    threshold_type = "Actual"
    contact_roles  = ["Owner"]
  }

  # Larm 2: prognosen säger att beloppet nås före månadens slut
  notification {
    operator       = "GreaterThanOrEqualTo"
    threshold      = 100
    threshold_type = "Forecasted"
    contact_roles  = ["Owner"]
  }
}
