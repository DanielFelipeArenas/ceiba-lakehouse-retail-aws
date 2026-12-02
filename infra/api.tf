# Root integration: uses the existing security module and AWS provider.
# Keep this file separate from Javier's main.tf and variables.tf.
variable "api_allowed_origins" {
  description = "Exact origins for the dashboard; add the deployed Vercel origin before release."
  type        = list(string)
  default     = ["http://localhost:3000"]
}

variable "api_data_settings" {
  description = "Non-secret dataset verification flags and coverage; empty until confirmed."
  type        = map(string)
  default     = {}
}

module "api" {
  source          = "./modules/api"
  proyecto        = var.proyecto
  api_role_arn    = module.security.api_role_arn
  neon_secret_arn = module.security.secret_neon_dw_lectura_arn
  lambda_zip_path = "${path.root}/../api/build/api_kpis.zip"
  allowed_origins = var.api_allowed_origins
  data_settings   = var.api_data_settings

  # Wait for the execution role policies and the secret resource.
  depends_on = [module.security]
}

output "api_endpoint" {
  description = "Base HTTPS URL for the Ceiba dashboard."
  value       = module.api.api_endpoint
}

output "api_lambda_function_name" {
  value = module.api.lambda_function_name
}
