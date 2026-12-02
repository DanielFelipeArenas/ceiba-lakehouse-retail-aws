locals {
  function_name = "${var.proyecto}-api-kpis"
  route_paths = toset([
    "/v1/kpis/sales-summary",
    "/v1/kpis/store-ranking",
    "/v1/kpis/sales-mix",
    "/v1/kpis/sales-targets",
    "/v1/kpis/sales-map",
    "/v1/kpis/products",
    "/v1/kpis/sales-by-time",
    "/v1/stores/open-status",
    "/v1/kpis/filter-options",
  ])
  default_data_settings = {
    SALES_DATA_VERIFIED         = "false"
    SALES_COVERAGE_START        = ""
    SALES_COVERAGE_END          = ""
    TARGET_DATA_VERIFIED        = "false"
    PAYMENT_DATA_VERIFIED       = "false"
    BRAND_DATA_VERIFIED         = "false"
    CATALOG_DATA_VERIFIED       = "false"
    SCHEDULE_DATA_VERIFIED      = "false"
    SCHEDULE_SNAPSHOT_DATE      = ""
    STORE_ACTIVE_STATUS         = ""
    STORE_CLOSED_STATUS         = ""
    SCHEDULE_WEEKDAY_CONVENTION = ""
  }
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${local.function_name}"
  retention_in_days = 7
}

resource "aws_lambda_function" "api_kpis" {
  function_name    = local.function_name
  role             = var.api_role_arn
  runtime          = "python3.12"
  handler          = "handler.lambda_handler"
  architectures    = ["x86_64"]
  filename         = var.lambda_zip_path
  source_code_hash = filebase64sha256(var.lambda_zip_path)
  memory_size      = 256
  timeout          = 25

  environment {
    variables = merge(local.default_data_settings, var.data_settings, {
      NEON_SECRET_ARN = var.neon_secret_arn
    })
  }

  depends_on = [aws_cloudwatch_log_group.lambda]
}

resource "aws_apigatewayv2_api" "api" {
  name          = "${var.proyecto}-kpis-http-api"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = var.allowed_origins
    allow_methods = ["GET", "OPTIONS"]
    allow_headers = ["Content-Type"]
    max_age       = 300
  }
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.api.id
  integration_type       = "AWS_PROXY"
  integration_method     = "POST"
  integration_uri        = aws_lambda_function.api_kpis.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_route" "get" {
  for_each = local.route_paths

  api_id             = aws_apigatewayv2_api.api.id
  route_key          = "GET ${each.value}"
  target             = "integrations/${aws_apigatewayv2_integration.lambda.id}"
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "api_gateway" {
  for_each = local.route_paths

  statement_id  = "AllowApiGateway-${replace(trimprefix(each.value, "/"), "/", "-")}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api_kpis.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.api.execution_arn}/$default/GET${each.value}"
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/apigateway/${var.proyecto}-kpis-http-api"
  retention_in_days = 7
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.api.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit    = 5
    throttling_burst_limit   = 10
    detailed_metrics_enabled = false
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api.arn
    format = jsonencode({
      requestId         = "$context.requestId"
      routeKey          = "$context.routeKey"
      status            = "$context.status"
      responseLength    = "$context.responseLength"
      responseLatency   = "$context.responseLatency"
      integrationStatus = "$context.integrationStatus"
    })
  }

  depends_on = [aws_apigatewayv2_route.get, aws_lambda_permission.api_gateway]
}
