"""
Cloud Function: Ingesta de archivos CSV de procurement hacia GCS y BigQuery.
Puede ser disparada por HTTP (Cloud Functions v2) o ejecutada localmente.
"""
import os
import logging
import json
from typing import Optional

from google.cloud import storage, bigquery
from google.cloud.exceptions import GoogleCloudError, NotFound

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

BUCKET_NAME = os.environ.get("BUCKET_NAME", "bucket-procurement-analytics")
PROJECT_ID = os.environ.get("PROJECT_ID", "procurement-pipeline-demo")
DATASET_ID = os.environ.get("DATASET_RAW", "raw_procurement")
DATA_FOLDER = os.environ.get("DATA_FOLDER", os.path.join(os.path.dirname(__file__), "../../data"))
GCS_RAW_PREFIX = "raw"

BQ_SCHEMAS = {
    "eban": [
        bigquery.SchemaField("BANFN", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("BNFPO", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("MATNR", "STRING"),
        bigquery.SchemaField("WERKS", "STRING"),
        bigquery.SchemaField("BEDAT", "DATE"),
        bigquery.SchemaField("MENGE", "FLOAT64"),
        bigquery.SchemaField("BSART", "STRING"),
        bigquery.SchemaField("AFNAM", "STRING"),
        bigquery.SchemaField("KNTTP", "STRING"),
    ],
    "ekpo": [
        bigquery.SchemaField("EBELN", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("EBELP", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("BANFN", "STRING"),
        bigquery.SchemaField("BNFPO", "STRING"),
        bigquery.SchemaField("MATNR", "STRING"),
        bigquery.SchemaField("NETWR", "FLOAT64"),
        bigquery.SchemaField("WERKS", "STRING"),
        bigquery.SchemaField("LIFNR", "STRING"),
        bigquery.SchemaField("BEDAT", "DATE"),
        bigquery.SchemaField("WAERS", "STRING"),
    ],
    "eket": [
        bigquery.SchemaField("EBELN", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("EBELP", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("EINDT", "DATE"),
        bigquery.SchemaField("MENGE", "FLOAT64"),
        bigquery.SchemaField("WEMNG", "FLOAT64"),
    ],
}


def upload_files_to_gcs(bucket_name: str, local_folder: str) -> list:
    """Sube archivos CSV desde una carpeta local a GCS bajo el prefijo 'raw/'.

    Args:
        bucket_name: Nombre del bucket de GCS destino.
        local_folder: Ruta local con los archivos CSV.

    Returns:
        Lista de nombres de archivos subidos exitosamente.

    Raises:
        GoogleCloudError: Si ocurre un error en la comunicación con GCS.
        FileNotFoundError: Si la carpeta local no existe.
    """
    if not os.path.isdir(local_folder):
        raise FileNotFoundError(f"La carpeta '{local_folder}' no existe.")

    client = storage.Client(project=PROJECT_ID)
    bucket = client.bucket(bucket_name)
    uploaded = []

    for filename in os.listdir(local_folder):
        if not filename.endswith(".csv"):
            continue

        local_path = os.path.join(local_folder, filename)
        gcs_path = f"{GCS_RAW_PREFIX}/{filename}"

        try:
            blob = bucket.blob(gcs_path)
            blob.upload_from_filename(local_path)
            logger.info("Subido: %s → gs://%s/%s", filename, bucket_name, gcs_path)
            uploaded.append(filename)
        except GoogleCloudError as exc:
            logger.error("Error subiendo %s: %s", filename, exc)
            raise

    logger.info("Ingesta GCS completa: %d archivos subidos.", len(uploaded))
    return uploaded


def load_csv_to_bigquery(
    bucket_name: str,
    table_name: str,
    project_id: str,
    dataset_id: str,
    write_disposition: str = bigquery.WriteDisposition.WRITE_TRUNCATE,
) -> bigquery.LoadJob:
    """Carga un CSV desde GCS a una tabla de BigQuery.

    Args:
        bucket_name: Bucket de GCS donde está el archivo.
        table_name: Nombre de la tabla (sin extensión). Debe existir en BQ_SCHEMAS.
        project_id: ID del proyecto de GCP.
        dataset_id: ID del dataset de BigQuery destino.
        write_disposition: Comportamiento si la tabla ya existe (TRUNCATE por defecto).

    Returns:
        El LoadJob de BigQuery finalizado.

    Raises:
        ValueError: Si table_name no tiene schema definido.
        GoogleCloudError: Si el job de BigQuery falla.
    """
    if table_name not in BQ_SCHEMAS:
        raise ValueError(
            f"Schema no definido para '{table_name}'. "
            f"Tablas válidas: {list(BQ_SCHEMAS.keys())}"
        )

    client = bigquery.Client(project=project_id)
    table_ref = f"{project_id}.{dataset_id}.{table_name}"
    uri = f"gs://{bucket_name}/{GCS_RAW_PREFIX}/{table_name}.csv"

    job_config = bigquery.LoadJobConfig(
        schema=BQ_SCHEMAS[table_name],
        source_format=bigquery.SourceFormat.CSV,
        skip_leading_rows=1,
        write_disposition=write_disposition,
        allow_quoted_newlines=True,
        ignore_unknown_values=False,
    )

    logger.info("Iniciando carga: %s → %s", uri, table_ref)
    load_job = client.load_table_from_uri(uri, table_ref, job_config=job_config)
    load_job.result()  # Bloquea hasta que finalice

    table = client.get_table(table_ref)
    logger.info(
        "Carga completada: %s filas en %s", table.num_rows, table_ref
    )
    return load_job


def run_pipeline(request=None) -> tuple:
    """Handler principal: sube CSVs a GCS y los carga en BigQuery.

    Compatible con Cloud Functions HTTP trigger y ejecución local.

    Args:
        request: flask.Request (sólo necesario en Cloud Functions).

    Returns:
        Tupla (mensaje, código HTTP).
    """
    logger.info("=== Iniciando pipeline de ingesta procurement ===")
    result = {"gcs_uploaded": [], "bq_loaded": [], "errors": []}

    try:
        uploaded = upload_files_to_gcs(BUCKET_NAME, DATA_FOLDER)
        result["gcs_uploaded"] = uploaded
    except Exception as exc:
        logger.error("Fallo en carga GCS: %s", exc)
        result["errors"].append(f"GCS: {exc}")
        return json.dumps(result), 500

    for table_name in BQ_SCHEMAS:
        try:
            load_csv_to_bigquery(BUCKET_NAME, table_name, PROJECT_ID, DATASET_ID)
            result["bq_loaded"].append(table_name)
        except Exception as exc:
            logger.error("Fallo cargando %s en BigQuery: %s", table_name, exc)
            result["errors"].append(f"BQ/{table_name}: {exc}")

    if result["errors"]:
        return json.dumps(result), 207  # Éxito parcial

    logger.info("=== Pipeline finalizado exitosamente ===")
    return json.dumps(result), 200


if __name__ == "__main__":
    body, status = run_pipeline()
    print(f"Status: {status}\n{body}")
