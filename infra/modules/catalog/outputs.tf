output "bases" {
  value = [for b in aws_glue_catalog_database.capa : b.name]
}

output "crawler_landing" {
  value = aws_glue_crawler.landing.name
}