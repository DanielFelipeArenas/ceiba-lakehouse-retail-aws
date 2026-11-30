module "observability" {
  source       = "./modules/observability"
  proyecto     = var.proyecto
  alert_emails = var.alert_emails
}