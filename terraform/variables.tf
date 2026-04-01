variable "project_id" {
  description = "ID del proyecto de GCP"
  type        = string
  default     = "procurement-pipeline-demo"
}

variable "region" {
  description = "Región principal de GCP"
  type        = string
  default     = "us-central1"
}

variable "bucket_name" {
  description = "Nombre del bucket de GCS para datos raw"
  type        = string
  default     = "bucket-procurement-analytics"
}

variable "dataset_raw" {
  description = "Dataset de BigQuery para datos crudos (capa raw)"
  type        = string
  default     = "raw_procurement"
}

variable "dataset_marts" {
  description = "Dataset de BigQuery para modelos marts"
  type        = string
  default     = "procurement_analytics"
}

variable "dataset_assertions" {
  description = "Dataset de BigQuery para assertions de calidad (Dataform)"
  type        = string
  default     = "procurement_analytics_assertions"
}

variable "cloud_function_name" {
  description = "Nombre de la Cloud Function de ingesta"
  type        = string
  default     = "upload-procurement-data"
}

variable "service_account_name" {
  description = "Nombre de la service account principal del pipeline"
  type        = string
  default     = "procurement-pipeline-sa"
}

variable "dataform_repository_name" {
  description = "Nombre del repositorio de Dataform en GCP"
  type        = string
  default     = "procurement-analytics"
}

variable "dataform_git_url" {
  description = "URL del repositorio Git para Dataform (GitHub/GitLab)"
  type        = string
  default     = "https://github.com/your-org/data-engineering-procurement-analytics.git"
}

variable "dataform_git_token" {
  description = "Token de acceso personal de Git para Dataform (guardado en Secret Manager)"
  type        = string
  sensitive   = true
  default     = ""
}

variable "composer_environment_name" {
  description = "Nombre del entorno de Cloud Composer (Airflow)"
  type        = string
  default     = "procurement-composer"
}

variable "alert_email" {
  description = "Correo electrónico para recibir alertas de monitoring"
  type        = string
  default     = "data-engineering@example.com"
}
