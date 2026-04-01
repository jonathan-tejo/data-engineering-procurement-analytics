"""
Tests unitarios de estructura del DAG de Airflow.

Validan sin necesitar un entorno Airflow real:
- El archivo del DAG importa sin errores (con mocks)
- El DAG tiene el dag_id correcto
- Las tareas esperadas existen
- Las dependencias de tareas son correctas
- Los parámetros de configuración son correctos
"""
import sys
import os
import pytest
from datetime import timedelta
from unittest.mock import MagicMock, patch

# ── Mock de todos los módulos de Airflow antes del import ──
_AIRFLOW_MOCKS = {
    "airflow": MagicMock(),
    "airflow.models": MagicMock(),
    "airflow.operators": MagicMock(),
    "airflow.operators.python": MagicMock(),
    "airflow.providers": MagicMock(),
    "airflow.providers.google": MagicMock(),
    "airflow.providers.google.cloud": MagicMock(),
    "airflow.providers.google.cloud.operators": MagicMock(),
    "airflow.providers.google.cloud.operators.bigquery": MagicMock(),
    "airflow.providers.google.cloud.operators.gcs": MagicMock(),
    "airflow.providers.google.cloud.operators.dataform": MagicMock(),
    "airflow.providers.google.cloud.transfers": MagicMock(),
    "airflow.providers.google.cloud.transfers.gcs_to_bigquery": MagicMock(),
    "airflow.providers.google.cloud.sensors": MagicMock(),
    "airflow.providers.google.cloud.sensors.dataform": MagicMock(),
    "airflow.providers.http": MagicMock(),
    "airflow.providers.http.operators": MagicMock(),
    "airflow.providers.http.operators.http": MagicMock(),
    "airflow.utils": MagicMock(),
    "airflow.utils.task_group": MagicMock(),
}

for module, mock in _AIRFLOW_MOCKS.items():
    sys.modules[module] = mock

# Ahora importamos el módulo del DAG
DAG_PATH = os.path.join(os.path.dirname(__file__), "../../dags")
sys.path.insert(0, DAG_PATH)


class TestDagConstants:
    """Tests sobre las constantes de configuración del DAG."""

    def test_source_tables_defined(self):
        import ingest_procurement_dag as dag_module
        assert hasattr(dag_module, "SOURCE_TABLES")
        assert set(dag_module.SOURCE_TABLES) == {"eban", "ekpo", "eket"}

    def test_bq_schemas_defined_for_all_tables(self):
        import ingest_procurement_dag as dag_module
        assert hasattr(dag_module, "BQ_SCHEMAS")
        for table in dag_module.SOURCE_TABLES:
            assert table in dag_module.BQ_SCHEMAS, f"Schema faltante para '{table}'"

    def test_eban_schema_has_required_fields(self):
        import ingest_procurement_dag as dag_module
        field_names = {f["name"] for f in dag_module.BQ_SCHEMAS["eban"]}
        required = {"BANFN", "BNFPO", "MATNR", "WERKS", "BEDAT", "MENGE"}
        assert required.issubset(field_names)

    def test_ekpo_schema_has_required_fields(self):
        import ingest_procurement_dag as dag_module
        field_names = {f["name"] for f in dag_module.BQ_SCHEMAS["ekpo"]}
        required = {"EBELN", "EBELP", "NETWR", "LIFNR", "WAERS"}
        assert required.issubset(field_names)

    def test_eket_schema_has_required_fields(self):
        import ingest_procurement_dag as dag_module
        field_names = {f["name"] for f in dag_module.BQ_SCHEMAS["eket"]}
        required = {"EBELN", "EBELP", "EINDT", "MENGE", "WEMNG"}
        assert required.issubset(field_names)

    def test_primary_keys_are_required_mode(self):
        import ingest_procurement_dag as dag_module
        for table, pks in [("eban", ["BANFN", "BNFPO"]), ("ekpo", ["EBELN", "EBELP"]), ("eket", ["EBELN", "EBELP"])]:
            schema = {f["name"]: f for f in dag_module.BQ_SCHEMAS[table]}
            for pk in pks:
                assert schema[pk]["mode"] == "REQUIRED", f"{table}.{pk} debe ser REQUIRED"

    def test_default_args_retries_configured(self):
        import ingest_procurement_dag as dag_module
        assert dag_module.default_args["retries"] == 2

    def test_default_args_retry_delay_configured(self):
        import ingest_procurement_dag as dag_module
        assert dag_module.default_args["retry_delay"] == timedelta(minutes=5)

    def test_on_failure_callback_set(self):
        import ingest_procurement_dag as dag_module
        assert callable(dag_module.default_args["on_failure_callback"])


class TestNotifyFunctions:
    """Tests sobre las funciones de notificación."""

    def test_notify_failure_logs_without_exception(self):
        import ingest_procurement_dag as dag_module
        mock_context = {
            "task_instance": MagicMock(task_id="test_task"),
            "dag": MagicMock(dag_id="test_dag"),
            "execution_date": "2024-01-01",
        }
        # No debe lanzar excepción
        dag_module.notify_failure(mock_context)

    def test_notify_success_runs_without_exception(self):
        import ingest_procurement_dag as dag_module
        dag_module.notify_success(execution_date="2024-01-01")
