"""Configuración centralizada del proyecto procurement analytics."""
import os

# GCP
PROJECT_ID = os.environ.get("PROJECT_ID", "procurement-pipeline-demo")
REGION = os.environ.get("REGION", "us-central1")

# Cloud Storage
BUCKET_NAME = os.environ.get("BUCKET_NAME", "bucket-procurement-analytics")
GCS_RAW_PREFIX = "raw"

# BigQuery
DATASET_RAW = os.environ.get("DATASET_RAW", "raw_procurement")
DATASET_STAGING = "staging"
DATASET_MARTS = "procurement_analytics"
DATASET_ASSERTIONS = "procurement_analytics_assertions"

# Tablas fuente
SOURCE_TABLES = ["eban", "ekpo", "eket"]

# Dataform
DATAFORM_REPOSITORY = os.environ.get("DATAFORM_REPOSITORY", "procurement-analytics")
DATAFORM_WORKSPACE = os.environ.get("DATAFORM_WORKSPACE", "main")

# Schemas BigQuery por tabla
BQ_SCHEMAS = {
    "eban": [
        {"name": "BANFN", "type": "STRING", "mode": "REQUIRED"},
        {"name": "BNFPO", "type": "STRING", "mode": "REQUIRED"},
        {"name": "MATNR", "type": "STRING", "mode": "NULLABLE"},
        {"name": "WERKS", "type": "STRING", "mode": "NULLABLE"},
        {"name": "BEDAT", "type": "DATE", "mode": "NULLABLE"},
        {"name": "MENGE", "type": "FLOAT64", "mode": "NULLABLE"},
        {"name": "BSART", "type": "STRING", "mode": "NULLABLE"},
        {"name": "AFNAM", "type": "STRING", "mode": "NULLABLE"},
        {"name": "KNTTP", "type": "STRING", "mode": "NULLABLE"},
    ],
    "ekpo": [
        {"name": "EBELN", "type": "STRING", "mode": "REQUIRED"},
        {"name": "EBELP", "type": "STRING", "mode": "REQUIRED"},
        {"name": "BANFN", "type": "STRING", "mode": "NULLABLE"},
        {"name": "BNFPO", "type": "STRING", "mode": "NULLABLE"},
        {"name": "MATNR", "type": "STRING", "mode": "NULLABLE"},
        {"name": "NETWR", "type": "FLOAT64", "mode": "NULLABLE"},
        {"name": "WERKS", "type": "STRING", "mode": "NULLABLE"},
        {"name": "LIFNR", "type": "STRING", "mode": "NULLABLE"},
        {"name": "BEDAT", "type": "DATE", "mode": "NULLABLE"},
        {"name": "WAERS", "type": "STRING", "mode": "NULLABLE"},
    ],
    "eket": [
        {"name": "EBELN", "type": "STRING", "mode": "REQUIRED"},
        {"name": "EBELP", "type": "STRING", "mode": "REQUIRED"},
        {"name": "EINDT", "type": "DATE", "mode": "NULLABLE"},
        {"name": "MENGE", "type": "FLOAT64", "mode": "NULLABLE"},
        {"name": "WEMNG", "type": "FLOAT64", "mode": "NULLABLE"},
    ],
}
