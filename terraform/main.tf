terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 5.0"
    }
  }

  # Opcional: backend remoto en GCS para estado compartido
  # backend "gcs" {
  #   bucket = "tfstate-procurement-pipeline"
  #   prefix = "terraform/state"
  # }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

provider "google-beta" {
  project = var.project_id
  region  = var.region
}

# ═══════════════════════════════════════════════════════
# APIs habilitadas
# ═══════════════════════════════════════════════════════
locals {
  apis = [
    "bigquery.googleapis.com",
    "storage.googleapis.com",
    "cloudfunctions.googleapis.com",
    "cloudbuild.googleapis.com",
    "run.googleapis.com",
    "dataform.googleapis.com",
    "composer.googleapis.com",
    "monitoring.googleapis.com",
    "logging.googleapis.com",
    "iam.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "secretmanager.googleapis.com",
  ]
}

resource "google_project_service" "apis" {
  for_each           = toset(local.apis)
  service            = each.value
  disable_on_destroy = false
}

# ═══════════════════════════════════════════════════════
# Service Accounts
# ═══════════════════════════════════════════════════════

# SA principal del pipeline (Cloud Function + DAG)
resource "google_service_account" "pipeline_sa" {
  account_id   = var.service_account_name
  display_name = "Procurement Pipeline SA"
  description  = "Usada por Cloud Function, Airflow y Dataform para leer/escribir en GCS y BigQuery"
}

# SA de Dataform
resource "google_service_account" "dataform_sa" {
  account_id   = "dataform-sa"
  display_name = "Dataform Service Account"
  description  = "Usada por Dataform para transformaciones en BigQuery"
}

# SA de Cloud Composer / Airflow
resource "google_service_account" "composer_sa" {
  account_id   = "composer-sa"
  display_name = "Cloud Composer Service Account"
  description  = "Usada por el entorno de Airflow para orquestar el pipeline"
}

# SA de solo lectura para analistas / dashboards
resource "google_service_account" "analytics_reader_sa" {
  account_id   = "analytics-reader-sa"
  display_name = "Analytics Reader SA"
  description  = "Acceso de solo lectura a los marts de BigQuery para dashboards"
}

# ═══════════════════════════════════════════════════════
# IAM — Roles por Service Account
# ═══════════════════════════════════════════════════════

# pipeline_sa — lectura/escritura GCS + BQ
resource "google_project_iam_member" "pipeline_bq_editor" {
  project = var.project_id
  role    = "roles/bigquery.dataEditor"
  member  = "serviceAccount:${google_service_account.pipeline_sa.email}"
}

resource "google_project_iam_member" "pipeline_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.pipeline_sa.email}"
}

resource "google_project_iam_member" "pipeline_storage_admin" {
  project = var.project_id
  role    = "roles/storage.objectAdmin"
  member  = "serviceAccount:${google_service_account.pipeline_sa.email}"
}

resource "google_project_iam_member" "pipeline_log_writer" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.pipeline_sa.email}"
}

# dataform_sa — editor de datos BQ
resource "google_project_iam_member" "dataform_bq_editor" {
  project = var.project_id
  role    = "roles/bigquery.dataEditor"
  member  = "serviceAccount:${google_service_account.dataform_sa.email}"
}

resource "google_project_iam_member" "dataform_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.dataform_sa.email}"
}

resource "google_project_iam_member" "dataform_storage_viewer" {
  project = var.project_id
  role    = "roles/storage.objectViewer"
  member  = "serviceAccount:${google_service_account.dataform_sa.email}"
}

# composer_sa — worker de Composer
resource "google_project_iam_member" "composer_worker" {
  project = var.project_id
  role    = "roles/composer.worker"
  member  = "serviceAccount:${google_service_account.composer_sa.email}"
}

resource "google_project_iam_member" "composer_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.composer_sa.email}"
}

resource "google_project_iam_member" "composer_storage_admin" {
  project = var.project_id
  role    = "roles/storage.objectAdmin"
  member  = "serviceAccount:${google_service_account.composer_sa.email}"
}

resource "google_project_iam_member" "composer_functions_invoker" {
  project = var.project_id
  role    = "roles/cloudfunctions.invoker"
  member  = "serviceAccount:${google_service_account.composer_sa.email}"
}

# analytics_reader_sa — solo lectura en marts
resource "google_bigquery_dataset_iam_member" "reader_marts" {
  dataset_id = google_bigquery_dataset.procurement_dataset.dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.analytics_reader_sa.email}"
}

resource "google_project_iam_member" "reader_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.analytics_reader_sa.email}"
}

# ═══════════════════════════════════════════════════════
# Cloud Storage
# ═══════════════════════════════════════════════════════

resource "google_storage_bucket" "procurement_data_bucket" {
  name                        = var.bucket_name
  location                    = "US"
  uniform_bucket_level_access = true
  force_destroy               = false

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition { age = 90 }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }

  lifecycle_rule {
    condition { age = 365 }
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
  }
}

resource "google_storage_bucket" "function_source_bucket" {
  name          = "${var.project_id}-cf-source"
  location      = var.region
  force_destroy = true
}

resource "google_storage_bucket" "composer_dags_bucket" {
  name          = "${var.project_id}-composer-dags"
  location      = var.region
  force_destroy = false
}

# ═══════════════════════════════════════════════════════
# BigQuery — Datasets
# ═══════════════════════════════════════════════════════

resource "google_bigquery_dataset" "raw_procurement" {
  dataset_id    = var.dataset_raw
  location      = "US"
  description   = "Datos crudos cargados desde GCS (EBAN, EKPO, EKET)"
  delete_contents_on_destroy = true

  access {
    role          = "OWNER"
    user_by_email = google_service_account.pipeline_sa.email
  }
  access {
    role          = "WRITER"
    user_by_email = google_service_account.dataform_sa.email
  }
}

resource "google_bigquery_dataset" "staging_dataset" {
  dataset_id    = "staging"
  location      = "US"
  description   = "Datos normalizados por Dataform (capa staging)"
  delete_contents_on_destroy = true

  access {
    role          = "OWNER"
    user_by_email = google_service_account.dataform_sa.email
  }
  access {
    role          = "READER"
    user_by_email = google_service_account.pipeline_sa.email
  }
}

resource "google_bigquery_dataset" "procurement_dataset" {
  dataset_id    = var.dataset_marts
  location      = "US"
  description   = "Modelos marts transformados (compras, KPIs, ciclo)"
  delete_contents_on_destroy = true

  access {
    role          = "OWNER"
    user_by_email = google_service_account.dataform_sa.email
  }
  access {
    role          = "READER"
    user_by_email = google_service_account.analytics_reader_sa.email
  }
}

resource "google_bigquery_dataset" "procurement_assertions" {
  dataset_id    = var.dataset_assertions
  location      = "US"
  description   = "Resultados de assertions de calidad de datos (Dataform)"
  delete_contents_on_destroy = true

  access {
    role          = "OWNER"
    user_by_email = google_service_account.dataform_sa.email
  }
}

# ═══════════════════════════════════════════════════════
# BigQuery — Tablas raw (con schema)
# ═══════════════════════════════════════════════════════

resource "google_bigquery_table" "eban" {
  dataset_id          = google_bigquery_dataset.raw_procurement.dataset_id
  table_id            = "eban"
  deletion_protection = false
  description         = "SAP Purchase Requisitions — EBAN"

  schema = jsonencode([
    { name = "BANFN", type = "STRING",  mode = "REQUIRED", description = "Número de solicitud de pedido" },
    { name = "BNFPO", type = "STRING",  mode = "REQUIRED", description = "Posición de la solicitud" },
    { name = "MATNR", type = "STRING",  mode = "NULLABLE", description = "Número de material" },
    { name = "WERKS", type = "STRING",  mode = "NULLABLE", description = "Centro / Planta" },
    { name = "BEDAT", type = "DATE",    mode = "NULLABLE", description = "Fecha de creación de solicitud" },
    { name = "MENGE", type = "FLOAT64", mode = "NULLABLE", description = "Cantidad solicitada" },
    { name = "BSART", type = "STRING",  mode = "NULLABLE", description = "Clase de documento (NB, FO, etc.)" },
    { name = "AFNAM", type = "STRING",  mode = "NULLABLE", description = "Nombre del solicitante" },
    { name = "KNTTP", type = "STRING",  mode = "NULLABLE", description = "Indicador de imputación (K, P, etc.)" }
  ])
}

resource "google_bigquery_table" "ekpo" {
  dataset_id          = google_bigquery_dataset.raw_procurement.dataset_id
  table_id            = "ekpo"
  deletion_protection = false
  description         = "SAP Purchase Order Items — EKPO"

  schema = jsonencode([
    { name = "EBELN", type = "STRING",  mode = "REQUIRED", description = "Número de orden de compra" },
    { name = "EBELP", type = "STRING",  mode = "REQUIRED", description = "Posición de la OC" },
    { name = "BANFN", type = "STRING",  mode = "NULLABLE", description = "Solicitud de referencia" },
    { name = "BNFPO", type = "STRING",  mode = "NULLABLE", description = "Posición de solicitud de referencia" },
    { name = "MATNR", type = "STRING",  mode = "NULLABLE", description = "Número de material" },
    { name = "NETWR", type = "FLOAT64", mode = "NULLABLE", description = "Valor neto de la posición" },
    { name = "WERKS", type = "STRING",  mode = "NULLABLE", description = "Centro / Planta" },
    { name = "LIFNR", type = "STRING",  mode = "NULLABLE", description = "Número de proveedor (LIFNR)" },
    { name = "BEDAT", type = "DATE",    mode = "NULLABLE", description = "Fecha de la orden de compra" },
    { name = "WAERS", type = "STRING",  mode = "NULLABLE", description = "Moneda del documento" }
  ])
}

resource "google_bigquery_table" "eket" {
  dataset_id          = google_bigquery_dataset.raw_procurement.dataset_id
  table_id            = "eket"
  deletion_protection = false
  description         = "SAP Delivery Schedule Lines — EKET"

  schema = jsonencode([
    { name = "EBELN",  type = "STRING",  mode = "REQUIRED", description = "Número de OC" },
    { name = "EBELP",  type = "STRING",  mode = "REQUIRED", description = "Posición de OC" },
    { name = "EINDT",  type = "DATE",    mode = "NULLABLE", description = "Fecha programada de entrega" },
    { name = "MENGE",  type = "FLOAT64", mode = "NULLABLE", description = "Cantidad programada en esta fecha" },
    { name = "WEMNG",  type = "FLOAT64", mode = "NULLABLE", description = "Cantidad de entrada de mercancía (GR)" }
  ])
}

# ═══════════════════════════════════════════════════════
# BigQuery — Vistas analíticas en el dataset marts
# ═══════════════════════════════════════════════════════

resource "google_bigquery_table" "view_compras_abiertas" {
  dataset_id          = google_bigquery_dataset.procurement_dataset.dataset_id
  table_id            = "vw_compras_abiertas"
  deletion_protection = false
  description         = "Vista: OC con entrega pendiente o parcial"

  view {
    query = <<-SQL
      SELECT
        banfn, bnfpo, ebeln, matnr, werks, proveedor,
        fecha_solicitud, fecha_oc, fecha_entrega_programada,
        valor_oc, cantidad_programada, cantidad_entregada,
        estado_entrega, dias_ciclo_total
      FROM `${var.project_id}.${var.dataset_marts}.compras`
      WHERE estado_entrega IN ('sin_entrega', 'entrega_parcial')
        AND fecha_entrega_programada <= CURRENT_DATE()
    SQL
    use_legacy_sql = false
  }

  depends_on = [google_bigquery_dataset.procurement_dataset]
}

resource "google_bigquery_table" "view_gasto_por_proveedor" {
  dataset_id          = google_bigquery_dataset.procurement_dataset.dataset_id
  table_id            = "vw_gasto_por_proveedor"
  deletion_protection = false
  description         = "Vista: gasto total y número de OC por proveedor"

  view {
    query = <<-SQL
      SELECT
        proveedor,
        moneda,
        COUNT(DISTINCT ebeln)    AS total_oc,
        SUM(valor_oc)            AS gasto_total,
        AVG(valor_oc)            AS gasto_promedio,
        MIN(fecha_oc)            AS primera_oc,
        MAX(fecha_oc)            AS ultima_oc
      FROM `${var.project_id}.${var.dataset_marts}.compras`
      WHERE proveedor IS NOT NULL
      GROUP BY proveedor, moneda
      ORDER BY gasto_total DESC
    SQL
    use_legacy_sql = false
  }

  depends_on = [google_bigquery_dataset.procurement_dataset]
}

resource "google_bigquery_table" "view_alertas_precio" {
  dataset_id          = google_bigquery_dataset.procurement_dataset.dataset_id
  table_id            = "vw_alertas_precio_alto"
  deletion_protection = false
  description         = "Vista: OC con precio unitario 20% por encima del promedio del material"

  view {
    query = <<-SQL
      SELECT
        banfn, ebeln, matnr, werks, proveedor,
        fecha_oc, valor_oc, precio_unitario,
        desviacion_valor_vs_material,
        alerta_precio_alto
      FROM `${var.project_id}.${var.dataset_marts}.ciclo_compras`
      WHERE alerta_precio_alto = TRUE
      ORDER BY desviacion_valor_vs_material DESC
    SQL
    use_legacy_sql = false
  }

  depends_on = [google_bigquery_dataset.procurement_dataset]
}

resource "google_bigquery_table" "view_kpis_ejecutivos" {
  dataset_id          = google_bigquery_dataset.procurement_dataset.dataset_id
  table_id            = "vw_kpis_ejecutivos"
  deletion_protection = false
  description         = "Vista: KPIs consolidados por planta para dashboard ejecutivo"

  view {
    query = <<-SQL
      SELECT
        werks,
        total_solicitudes,
        total_oc,
        gasto_total_usd,
        ciclo_promedio_dias,
        pct_entregas_completas,
        pct_sin_entrega,
        unidades_faltantes,
        _loaded_at AS ultima_actualizacion
      FROM `${var.project_id}.${var.dataset_marts}.kpis_procurement`
    SQL
    use_legacy_sql = false
  }

  depends_on = [google_bigquery_dataset.procurement_dataset]
}

# ═══════════════════════════════════════════════════════
# Cloud Function v2 — Ingesta
# ═══════════════════════════════════════════════════════

resource "google_storage_bucket_object" "function_source" {
  name   = "source/upload_to_gcs.zip"
  bucket = google_storage_bucket.function_source_bucket.name
  source = "../cloudfunctions/upload_to_gcs_deploy.zip"
}

resource "google_cloudfunctions2_function" "ingest_function" {
  name     = var.cloud_function_name
  location = var.region

  build_config {
    runtime     = "python311"
    entry_point = "run_pipeline"
    source {
      storage_source {
        bucket = google_storage_bucket.function_source_bucket.name
        object = google_storage_bucket_object.function_source.name
      }
    }
  }

  service_config {
    max_instance_count    = 3
    min_instance_count    = 0
    available_memory      = "512M"
    timeout_seconds       = 300
    service_account_email = google_service_account.pipeline_sa.email

    environment_variables = {
      PROJECT_ID  = var.project_id
      BUCKET_NAME = var.bucket_name
      DATASET_RAW = var.dataset_raw
    }
  }

  depends_on = [
    google_project_service.apis,
    google_storage_bucket_object.function_source,
  ]
}

# Permiso para que Composer invoque la Cloud Function
resource "google_cloud_run_service_iam_member" "composer_invokes_function" {
  location = var.region
  service  = google_cloudfunctions2_function.ingest_function.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.composer_sa.email}"
}

# ═══════════════════════════════════════════════════════
# Dataform Repository
# ═══════════════════════════════════════════════════════

resource "google_dataform_repository" "procurement_repo" {
  provider = google-beta
  name     = var.dataform_repository_name
  region   = var.region

  git_remote_settings {
    url                                 = var.dataform_git_url
    default_branch                      = "main"
    authentication_token_secret_version = google_secret_manager_secret_version.dataform_git_token.name
  }

  workspace_compilation_overrides {
    default_database = var.project_id
  }
}

resource "google_dataform_repository_iam_member" "dataform_sa_admin" {
  provider   = google-beta
  project    = var.project_id
  region     = var.region
  repository = google_dataform_repository.procurement_repo.name
  role       = "roles/dataform.admin"
  member     = "serviceAccount:${google_service_account.dataform_sa.email}"
}

# ═══════════════════════════════════════════════════════
# Secret Manager — token de Git para Dataform
# ═══════════════════════════════════════════════════════

resource "google_secret_manager_secret" "dataform_git_token" {
  secret_id = "dataform-git-token"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_version" "dataform_git_token" {
  secret      = google_secret_manager_secret.dataform_git_token.id
  secret_data = var.dataform_git_token
}

resource "google_secret_manager_secret_iam_member" "dataform_sa_secret_access" {
  secret_id = google_secret_manager_secret.dataform_git_token.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.dataform_sa.email}"
}

# ═══════════════════════════════════════════════════════
# Cloud Composer (Airflow)
# ═══════════════════════════════════════════════════════

resource "google_composer_environment" "procurement_composer" {
  name   = var.composer_environment_name
  region = var.region

  config {
    software_config {
      image_version = "composer-2.6.6-airflow-2.7.3"
      pypi_packages = {
        "apache-airflow-providers-google" = ">=10.0.0"
      }
      env_variables = {
        PROJECT_ID         = var.project_id
        BUCKET_NAME        = var.bucket_name
        DATAFORM_REPO      = var.dataform_repository_name
        DATAFORM_WORKSPACE = "main"
        DATASET_RAW        = var.dataset_raw
      }
    }

    node_config {
      service_account = google_service_account.composer_sa.email
    }

    workloads_config {
      scheduler {
        cpu        = 0.5
        memory_gb  = 1.875
        storage_gb = 1
        count      = 1
      }
      worker {
        cpu        = 0.5
        memory_gb  = 1.875
        storage_gb = 1
        min_count  = 1
        max_count  = 3
      }
    }

    environment_size = "ENVIRONMENT_SIZE_SMALL"
  }

  depends_on = [
    google_project_service.apis,
    google_project_iam_member.composer_worker,
  ]
}

# ═══════════════════════════════════════════════════════
# Monitoring — Alertas de calidad y pipeline
# ═══════════════════════════════════════════════════════

resource "google_monitoring_notification_channel" "email_alert" {
  display_name = "Procurement Pipeline Alerts"
  type         = "email"
  labels = {
    email_address = var.alert_email
  }
}

resource "google_monitoring_alert_policy" "function_errors" {
  display_name = "Cloud Function Ingesta — Errores"
  combiner     = "OR"

  conditions {
    display_name = "Error rate > 0 en Cloud Function"
    condition_threshold {
      filter          = "resource.type=\"cloud_run_revision\" AND metric.type=\"run.googleapis.com/request_count\" AND metric.labels.response_code_class!=\"2xx\""
      duration        = "60s"
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_RATE"
      }
    }
  }

  notification_channels = [google_monitoring_notification_channel.email_alert.name]
  alert_strategy {
    auto_close = "1800s"
  }
}

resource "google_monitoring_alert_policy" "bq_assertion_failures" {
  display_name = "BigQuery — Fallos de assertions de calidad"
  combiner     = "OR"

  conditions {
    display_name = "Filas fallidas en dataset assertions > 0"
    condition_threshold {
      filter          = "resource.type=\"bigquery_dataset\" AND resource.labels.dataset_id=\"${var.dataset_assertions}\""
      duration        = "300s"
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      aggregations {
        alignment_period   = "300s"
        per_series_aligner = "ALIGN_MAX"
      }
    }
  }

  notification_channels = [google_monitoring_notification_channel.email_alert.name]
}
