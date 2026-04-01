output "bucket_raw_url" {
  description = "URL del bucket de GCS para datos raw"
  value       = "gs://${google_storage_bucket.procurement_data_bucket.name}"
}

output "dataset_raw_id" {
  description = "ID del dataset raw en BigQuery"
  value       = google_bigquery_dataset.raw_procurement.dataset_id
}

output "dataset_staging_id" {
  description = "ID del dataset staging en BigQuery"
  value       = google_bigquery_dataset.staging_dataset.dataset_id
}

output "dataset_marts_id" {
  description = "ID del dataset marts en BigQuery"
  value       = google_bigquery_dataset.procurement_dataset.dataset_id
}

output "dataset_assertions_id" {
  description = "ID del dataset assertions en BigQuery"
  value       = google_bigquery_dataset.procurement_assertions.dataset_id
}

output "pipeline_sa_email" {
  description = "Email de la service account principal del pipeline"
  value       = google_service_account.pipeline_sa.email
}

output "dataform_sa_email" {
  description = "Email de la service account de Dataform"
  value       = google_service_account.dataform_sa.email
}

output "composer_sa_email" {
  description = "Email de la service account de Cloud Composer"
  value       = google_service_account.composer_sa.email
}

output "analytics_reader_sa_email" {
  description = "Email de la service account de solo lectura (dashboards)"
  value       = google_service_account.analytics_reader_sa.email
}

output "cloud_function_uri" {
  description = "URI de invocación HTTP de la Cloud Function de ingesta"
  value       = google_cloudfunctions2_function.ingest_function.service_config[0].uri
}

output "composer_airflow_uri" {
  description = "URL de la interfaz web de Airflow (Cloud Composer)"
  value       = google_composer_environment.procurement_composer.config[0].airflow_uri
}

output "dataform_repository_id" {
  description = "ID del repositorio de Dataform"
  value       = google_dataform_repository.procurement_repo.id
}

output "git_token_secret_id" {
  description = "ID del secreto de Secret Manager que guarda el token de Git"
  value       = google_secret_manager_secret.dataform_git_token.secret_id
  sensitive   = true
}
