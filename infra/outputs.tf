output "glue_role_arn" {
  value = module.security.glue_role_arn
}

output "lambda_role_arn" {
  value = module.security.lambda_role_arn
}

output "sfn_role_arn" {
  value = module.security.sfn_role_arn
}

output "secret_neon_origen_arn" {
  value = module.security.secret_neon_origen_arn
}

output "secret_neon_dw_arn" {
  value = module.security.secret_neon_dw_arn
}

output "api_url" {
  value = module.api_gateway.api_url
}