output "job_names" {
  description = "Nombres reales para los estados de pipeline_retail."
  value       = { for key, job in aws_glue_job.etl : key => job.name }
}
