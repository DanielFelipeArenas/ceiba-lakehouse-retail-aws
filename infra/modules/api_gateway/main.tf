data "archive_file" "api_test" {
  type        = "zip"
  output_path = "${path.root}/.terraform/api_test.zip"

  source {
    filename = "index.py"
    content  = <<-PY
      import json

      def handler(event, context):
          return {
              "statusCode": 200,
              "headers": {"Content-Type": "application/json"},
              "body": json.dumps({"estado": "ok", "servicio": "ceiba-api", "datos": "provisional"}),
          }
    PY
  }
}

resource "aws_cloudwatch_log_group" "api_test" {
  name              = "/aws/lambda/${var.proyecto}-api-test"
  retention_in_days = 7
}

resource "aws_lambda_function" "api_test" {
  function_name    = "${var.proyecto}-api-test"
  role             = var.api_role_arn
  runtime          = "python3.12"
  handler          = "index.handler"
  timeout          = 5
  filename         = data.archive_file.api_test.output_path
  source_code_hash = data.archive_file.api_test.output_base64sha256

  depends_on = [aws_cloudwatch_log_group.api_test]
}

resource "aws_apigatewayv2_api" "ceiba" {
  name          = "${var.proyecto}-api"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = var.cors_origins
    allow_methods = ["GET", "OPTIONS"]
    allow_headers = ["content-type"]
    max_age       = 3600
  }
}

resource "aws_apigatewayv2_integration" "api_test" {
  api_id                 = aws_apigatewayv2_api.ceiba.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api_test.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "salud" {
  api_id    = aws_apigatewayv2_api.ceiba.id
  route_key = "GET /salud"
  target    = "integrations/${aws_apigatewayv2_integration.api_test.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.ceiba.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 10
    throttling_rate_limit  = 5
  }
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api_test.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.ceiba.execution_arn}/*/*"
}