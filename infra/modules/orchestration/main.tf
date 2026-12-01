resource "aws_dynamodb_table" "etl_control" {
  name         = "etl_control"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "lote_id"

  attribute {
    name = "lote_id"
    type = "S"
  }
}