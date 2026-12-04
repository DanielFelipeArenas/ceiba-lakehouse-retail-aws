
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
    variables = merge(
      local.default_data_settings,
      var.data_settings,
      {
        NEON_SECRET_ARN = var.neon_secret_arn
      }
    )
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda
  ]
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = var.api_id
  integration_type       = "AWS_PROXY"
  integration_method     = "POST"
  integration_uri        = aws_lambda_function.api_kpis.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_lambda_permission" "api_gateway" {
  for_each = local.route_paths

  statement_id  = "AllowApiGateway-${replace(trimprefix(each.value, "/"), "/", "-")}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api_kpis.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${var.api_execution_arn}/$default/GET${each.value}"
}

resource "aws_apigatewayv2_route" "get" {
  for_each = local.route_paths

  api_id             = var.api_id
  route_key          = "GET ${each.value}"
  target             = "integrations/${aws_apigatewayv2_integration.lambda.id}"
  authorization_type = "NONE"

  depends_on = [
    aws_lambda_permission.api_gateway
  ]
}
