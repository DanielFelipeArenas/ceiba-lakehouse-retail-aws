output "api_endpoint" {
  description = "Base HTTPS URL of the HTTP API."
  value       = aws_apigatewayv2_api.api.api_endpoint
}

output "lambda_function_name" {
  value = aws_lambda_function.api_kpis.function_name
}
