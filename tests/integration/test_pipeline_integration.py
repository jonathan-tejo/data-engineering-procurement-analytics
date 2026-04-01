"""
Tests de integración del pipeline de procurement.

Requieren credenciales reales de GCP y se marcan con @pytest.mark.integration.
Para ejecutarlos: pytest -m integration

Variables de entorno necesarias:
    PROJECT_ID, BUCKET_NAME, DATASET_RAW
"""
import os
import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def gcp_env():
    """Verifica que el entorno de GCP esté configurado."""
    project_id  = os.environ.get("PROJECT_ID")
    bucket_name = os.environ.get("BUCKET_NAME")
    dataset_raw = os.environ.get("DATASET_RAW")

    if not all([project_id, bucket_name, dataset_raw]):
        pytest.skip(
            "Tests de integración requieren PROJECT_ID, BUCKET_NAME y DATASET_RAW. "
            "Ejecuta: export PROJECT_ID=... BUCKET_NAME=... DATASET_RAW=..."
        )

    return {"project_id": project_id, "bucket_name": bucket_name, "dataset_raw": dataset_raw}


@pytest.mark.integration
def test_gcs_bucket_accessible(gcp_env):
    """Verifica que el bucket de GCS es accesible con las credenciales actuales."""
    from google.cloud import storage
    client = storage.Client(project=gcp_env["project_id"])
    bucket = client.bucket(gcp_env["bucket_name"])
    assert bucket.exists(), f"El bucket {gcp_env['bucket_name']} no existe o no es accesible"


@pytest.mark.integration
def test_bigquery_dataset_accessible(gcp_env):
    """Verifica que el dataset raw de BigQuery es accesible."""
    from google.cloud import bigquery
    client = bigquery.Client(project=gcp_env["project_id"])
    dataset_ref = f"{gcp_env['project_id']}.{gcp_env['dataset_raw']}"
    dataset = client.get_dataset(dataset_ref)
    assert dataset is not None


@pytest.mark.integration
def test_upload_and_load_pipeline_end_to_end(gcp_env):
    """
    Test E2E: sube CSVs a GCS y los carga en BigQuery.
    Verifica que las tablas resultantes tienen el número correcto de filas.
    """
    import sys
    cf_path = os.path.join(os.path.dirname(__file__), "../../cloudfunctions/upload_to_gcs")
    sys.path.insert(0, cf_path)
    import main

    data_folder = os.path.join(os.path.dirname(__file__), "../../data")
    uploaded = main.upload_files_to_gcs(gcp_env["bucket_name"], data_folder)
    assert len(uploaded) == 3, f"Se esperaban 3 archivos, se subieron {len(uploaded)}"

    for table in ["eban", "ekpo", "eket"]:
        main.load_csv_to_bigquery(
            gcp_env["bucket_name"], table,
            gcp_env["project_id"], gcp_env["dataset_raw"],
        )

    from google.cloud import bigquery
    bq = bigquery.Client(project=gcp_env["project_id"])

    for table, expected_rows in [("eban", 12), ("ekpo", 12), ("eket", 12)]:
        table_ref = f"{gcp_env['project_id']}.{gcp_env['dataset_raw']}.{table}"
        result = bq.query(f"SELECT COUNT(*) AS cnt FROM `{table_ref}`").result()
        count = list(result)[0]["cnt"]
        assert count == expected_rows, (
            f"Tabla {table}: se esperaban {expected_rows} filas, se encontraron {count}"
        )
