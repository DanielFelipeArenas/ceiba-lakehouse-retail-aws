output "api_url" {
  value = aws_apigatewayv2_api.ceiba.api_endpoint
}

output "api_id" {
  value = aws_apigatewayv2_api.ceiba.id
}

output "api_execution_arn" {
  value = aws_apigatewayv2_api.ceiba.execution_arn
}