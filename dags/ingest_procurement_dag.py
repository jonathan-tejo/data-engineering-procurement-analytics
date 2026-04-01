"""
DAG: ingest_procurement_dag
Pipeline completo de procurement:
  1. Sube CSVs a GCS (Cloud Function HTTP)
  2. Carga cada tabla raw en BigQuery (GCSToBigQueryOperator)
  3. Ejecuta transformaciones de Dataform (compilación + invocación)
  4. Valida calidad con BigQueryCheckOperator
  5. Notifica éxito o falla
"""

import os
import logging
from datetime import datetime, timedelta

from airflow import DAG
from airflow.models import Variable
from airflow.operators.python import PythonOperator
from airflow.providers.google.cloud.operators.bigquery import (
    BigQueryCheckOperator,
    BigQueryInsertJobOperator,
)
from airflow.providers.google.cloud.operators.gcs import GCSListObjectsOperator
from airflow.providers.google.cloud.transfers.gcs_to_bigquery import (
    GCSToBigQueryOperator,
)
from airflow.providers.google.cloud.operators.dataform import (
    DataformCreateCompilationResultOperator,
    DataformCreateWorkflowInvocationOperator,
)
from airflow.providers.google.cloud.sensors.dataform import (
    DataformWorkflowInvocationStateSensor,
)
from airflow.providers.http.operators.http import SimpleHttpOperator
from airflow.utils.task_group import TaskGroup

log = logging.getLogger(__name__)

# ─── Configuración ───────────────────────────────────────
PROJECT_ID         = os.environ.get("PROJECT_ID", "procurement-pipeline-demo")
BUCKET_NAME        = os.environ.get("BUCKET_NAME", "bucket-procurement-analytics")
DATASET_RAW        = os.environ.get("DATASET_RAW", "raw_procurement")
DATAFORM_REPO      = os.environ.get("DATAFORM_REPO", "procurement-analytics")
DATAFORM_WORKSPACE = os.environ.get("DATAFORM_WORKSPACE", "main")
GCS_PREFIX         = "raw"

SOURCE_TABLES = ["eban", "ekpo", "eket"]

BQ_SCHEMAS = {
    "eban": [
        {"name": "BANFN", "type": "STRING",  "mode": "REQUIRED"},
        {"name": "BNFPO", "type": "STRING",  "mode": "REQUIRED"},
        {"name": "MATNR", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "WERKS", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "BEDAT", "type": "DATE",    "mode": "NULLABLE"},
        {"name": "MENGE", "type": "FLOAT64", "mode": "NULLABLE"},
        {"name": "BSART", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "AFNAM", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "KNTTP", "type": "STRING",  "mode": "NULLABLE"},
    ],
    "ekpo": [
        {"name": "EBELN", "type": "STRING",  "mode": "REQUIRED"},
        {"name": "EBELP", "type": "STRING",  "mode": "REQUIRED"},
        {"name": "BANFN", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "BNFPO", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "MATNR", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "NETWR", "type": "FLOAT64", "mode": "NULLABLE"},
        {"name": "WERKS", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "LIFNR", "type": "STRING",  "mode": "NULLABLE"},
        {"name": "BEDAT", "type": "DATE",    "mode": "NULLABLE"},
        {"name": "WAERS", "type": "STRING",  "mode": "NULLABLE"},
    ],
    "eket": [
        {"name": "EBELN",  "type": "STRING",  "mode": "REQUIRED"},
        {"name": "EBELP",  "type": "STRING",  "mode": "REQUIRED"},
        {"name": "EINDT",  "type": "DATE",    "mode": "NULLABLE"},
        {"name": "MENGE",  "type": "FLOAT64", "mode": "NULLABLE"},
        {"name": "WEMNG",  "type": "FLOAT64", "mode": "NULLABLE"},
    ],
}


def notify_failure(context):
    """Callback ejecutado en cualquier tarea fallida del DAG."""
    task_id  = context["task_instance"].task_id
    dag_id   = context["dag"].dag_id
    exec_dt  = context["execution_date"]
    log.error(
        "DAG %s | Tarea '%s' falló en ejecución %s",
        dag_id, task_id, exec_dt,
    )
    # Aquí podrías enviar un mensaje a Slack, PagerDuty, etc.


def notify_success(**context):
    """Log de éxito al final del DAG."""
    log.info(
        "Pipeline procurement finalizado exitosamente. Ejecución: %s",
        context["execution_date"],
    )


# ─── Default args ─────────────────────────────────────────
default_args = {
    "owner":             "data-engineering",
    "depends_on_past":   False,
    "retries":           2,
    "retry_delay":       timedelta(minutes=5),
    "email_on_failure":  True,
    "email_on_retry":    False,
    "on_failure_callback": notify_failure,
}

# ─── DAG ──────────────────────────────────────────────────
with DAG(
    dag_id="ingest_procurement_dag",
    default_args=default_args,
    description="Pipeline completo procurement: GCS → BigQuery raw → Dataform → validación",
    schedule_interval="@daily",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    max_active_runs=1,
    tags=["procurement", "dataform", "bigquery", "gcs"],
    doc_md=__doc__,
) as dag:

    # ── 1. Invocar Cloud Function: sube CSVs a GCS ──────────
    trigger_ingest = SimpleHttpOperator(
        task_id="trigger_cloud_function_ingest",
        http_conn_id="google_cloud_function_conn",
        endpoint=f"/upload-procurement-data",
        method="POST",
        headers={"Content-Type": "application/json"},
        response_check=lambda response: response.status_code in (200, 207),
        log_response=True,
        doc_md="Dispara la Cloud Function que sube los CSVs locales a GCS.",
    )

    # ── 2. Cargar cada CSV de GCS a BigQuery ─────────────────
    with TaskGroup("load_to_bigquery", tooltip="Carga raw CSV → BigQuery") as load_group:
        load_tasks = []
        for table in SOURCE_TABLES:
            load_task = GCSToBigQueryOperator(
                task_id=f"load_{table}",
                bucket=BUCKET_NAME,
                source_objects=[f"{GCS_PREFIX}/{table}.csv"],
                destination_project_dataset_table=f"{PROJECT_ID}.{DATASET_RAW}.{table}",
                schema_fields=BQ_SCHEMAS[table],
                source_format="CSV",
                skip_leading_rows=1,
                write_disposition="WRITE_TRUNCATE",
                allow_quoted_newlines=True,
                gcp_conn_id="google_cloud_default",
                doc_md=f"Carga {table}.csv desde GCS a BigQuery raw.",
            )
            load_tasks.append(load_task)

    # ── 3. Transformaciones Dataform ──────────────────────────
    with TaskGroup("dataform_transform", tooltip="Ejecuta modelos Dataform en BigQuery") as dataform_group:

        compile_dataform = DataformCreateCompilationResultOperator(
            task_id="compile_dataform",
            project_id=PROJECT_ID,
            region="us-central1",
            repository_id=DATAFORM_REPO,
            compilation_result={
                "git_commitish": "main",
                "workspace": f"projects/{PROJECT_ID}/locations/us-central1/repositories/{DATAFORM_REPO}/workspaces/{DATAFORM_WORKSPACE}",
            },
            gcp_conn_id="google_cloud_default",
            doc_md="Compila el workspace de Dataform.",
        )

        invoke_dataform = DataformCreateWorkflowInvocationOperator(
            task_id="invoke_dataform",
            project_id=PROJECT_ID,
            region="us-central1",
            repository_id=DATAFORM_REPO,
            asynchronous=True,
            workflow_invocation={
                "compilation_result": "{{ task_instance.xcom_pull('dataform_transform.compile_dataform')['name'] }}",
            },
            gcp_conn_id="google_cloud_default",
            doc_md="Crea la invocación del workflow de Dataform.",
        )

        wait_dataform = DataformWorkflowInvocationStateSensor(
            task_id="wait_dataform_completion",
            project_id=PROJECT_ID,
            region="us-central1",
            repository_id=DATAFORM_REPO,
            workflow_invocation_id=(
                "{{ task_instance.xcom_pull('dataform_transform.invoke_dataform')['name'].split('/')[-1] }}"
            ),
            expected_statuses={"SUCCEEDED"},
            failure_statuses={"FAILED", "CANCELLED"},
            poke_interval=30,
            timeout=1800,
            gcp_conn_id="google_cloud_default",
            doc_md="Espera a que Dataform finalice todas las transformaciones.",
        )

        compile_dataform >> invoke_dataform >> wait_dataform

    # ── 4. Validaciones de calidad ────────────────────────────
    with TaskGroup("data_quality_checks", tooltip="Validaciones post-transformación") as quality_group:

        check_compras_not_empty = BigQueryCheckOperator(
            task_id="check_compras_not_empty",
            sql=f"SELECT COUNT(*) FROM `{PROJECT_ID}.{DATASET_RAW.replace('raw_procurement', 'procurement_analytics')}.compras`",
            use_legacy_sql=False,
            gcp_conn_id="google_cloud_default",
            doc_md="Valida que la tabla compras tenga al menos un registro.",
        )

        check_no_negative_values = BigQueryCheckOperator(
            task_id="check_no_negative_values",
            sql=f"""
                SELECT COUNT(*) = 0
                FROM `{PROJECT_ID}.procurement_analytics.compras`
                WHERE valor_oc < 0 OR cantidad_solicitada < 0
            """,
            use_legacy_sql=False,
            gcp_conn_id="google_cloud_default",
            doc_md="Valida que no haya valores negativos en campos de cantidad/valor.",
        )

        check_kpis_not_empty = BigQueryCheckOperator(
            task_id="check_kpis_not_empty",
            sql=f"SELECT COUNT(*) FROM `{PROJECT_ID}.procurement_analytics.kpis_procurement`",
            use_legacy_sql=False,
            gcp_conn_id="google_cloud_default",
            doc_md="Valida que la tabla de KPIs tenga datos.",
        )

    # ── 5. Notificación de éxito ──────────────────────────────
    success_notify = PythonOperator(
        task_id="notify_pipeline_success",
        python_callable=notify_success,
        doc_md="Log de confirmación de pipeline exitoso.",
    )

    # ── Dependencias globales ─────────────────────────────────
    trigger_ingest >> load_group >> dataform_group >> quality_group >> success_notify
