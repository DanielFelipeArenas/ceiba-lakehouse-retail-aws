
variable "api_data_settings" {
  description = "Non-secret dataset verification flags and coverage."
  type        = map(string)
  default     = {}
}

module "api" {
  source          = "./modules/api"
  proyecto        = var.proyecto
  api_role_arn    = module.security.api_role_arn
  neon_secret_arn = module.security.secret_neon_dw_lectura_arn
  lambda_zip_path = "${path.root}/../api/build/api_kpis.zip"

  api_id            = module.api_gateway.api_id
  api_execution_arn = module.api_gateway.api_execution_arn

  data_settings = var.api_data_settings

  depends_on = [module.security]
}

output "api_endpoint" {
  description = "Base HTTPS URL for the Ceiba dashboard."
  value       = module.api_gateway.api_url
}

output "api_lambda_function_name" {
  value = module.api.lambda_function_name
}
