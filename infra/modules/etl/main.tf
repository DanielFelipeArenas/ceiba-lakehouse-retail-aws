locals {
  bucket_uri = "s3://${var.bucket_name}"
  artifacts  = "${local.bucket_uri}/${trim(var.artifact_prefix, "/")}"
  catalogos  = "${local.bucket_uri}/landing/catalogos/csv"

  # Step Functions aporta las rutas de la instantánea y las fechas de cada ejecución.
  jobs = {
    to_silver = {
      "--bronze-database"  = "bronze_v2"
      "--divipola"         = "${local.catalogos}/divipola_geografia.csv"
      "--hash-secret-id"   = var.hmac_secret_name
      "--extra-py-files"   = "${local.artifacts}/src.zip"
      "--timezone-bronze"  = "America/Bogota"
      "--estados-anulados" = "A"
      "--datalake-formats" = "iceberg"
      "--conf" = join(" --conf ", [
        "spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
        "spark.sql.catalog.glue_catalog=org.apache.iceberg.spark.SparkCatalog",
        "spark.sql.catalog.glue_catalog.warehouse=${local.bucket_uri}/bronze/v2/",
        "spark.sql.catalog.glue_catalog.catalog-impl=org.apache.iceberg.aws.glue.GlueCatalog",
        "spark.sql.catalog.glue_catalog.io-impl=org.apache.iceberg.aws.s3.S3FileIO",
      ])
    }
    to_gold = {
      "--festivos"       = "${local.catalogos}/festivos_colombia.csv"
      "--metas"          = "${local.catalogos}/metas_venta.csv"
      "--extra-py-files" = "${local.artifacts}/src.zip"
    }
    load_serving = {
      "--secret-name"    = var.dw_secret_name
      "--extra-py-files" = "${local.artifacts}/src.zip"
    }
  }
}

resource "aws_glue_job" "etl" {
  for_each          = local.jobs
  name              = "${var.proyecto}-${replace(each.key, "_", "-")}"
  role_arn          = var.glue_role_arn
  glue_version      = "5.0"
  worker_type       = "G.1X"
  number_of_workers = 2
  default_arguments = each.value

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "${local.artifacts}/${each.key}.py"
  }
}
