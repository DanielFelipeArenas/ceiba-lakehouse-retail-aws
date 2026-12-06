variable "analytics_snapshot_id" {
  type        = string
  description = "Identificador de la instantanea validada de Silver y Gold."
}

# Gestiona los crawlers existentes sin alterar el crawler de Landing.
resource "aws_glue_crawler" "analytics" {
  for_each      = toset(["silver", "gold"])
  name          = "${var.proyecto}-${each.key}"
  database_name = aws_glue_catalog_database.capa[each.key].name
  role          = var.glue_role_arn

  s3_target {
    path       = "s3://${var.bucket_name}/${each.key}/runs/${var.analytics_snapshot_id}/"
    exclusions = []
  }

  recrawl_policy {
    recrawl_behavior = "CRAWL_EVERYTHING"
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "DEPRECATE_IN_DATABASE"
  }

  lineage_configuration {
    crawler_lineage_settings = "DISABLE"
  }

  lake_formation_configuration {
    use_lake_formation_credentials = false
  }

  configuration = jsonencode({
    Version              = 1.0
    CreatePartitionIndex = true
  })
}

output "crawlers_analytics" {
  value = { for layer, crawler in aws_glue_crawler.analytics : layer => crawler.name }
}
