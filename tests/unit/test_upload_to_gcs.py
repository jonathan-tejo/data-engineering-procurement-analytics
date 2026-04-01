"""
Tests unitarios para cloudfunctions/upload_to_gcs/main.py

Cubren:
- upload_files_to_gcs: éxito, filtrado de no-CSV, ruta GCS correcta, error GCS
- load_csv_to_bigquery: éxito, schema inválido, error en load job
- run_pipeline: éxito total, fallo GCS, fallo parcial BQ
"""
import json
import os
import sys
import pytest
from unittest.mock import MagicMock, patch, call

# Permite importar el módulo sin instalación de paquete
CF_PATH = os.path.join(os.path.dirname(__file__), "../../cloudfunctions/upload_to_gcs")
sys.path.insert(0, CF_PATH)

import main  # noqa: E402 — importar después de ajustar sys.path


# ═══════════════════════════════════════════════════════════
# upload_files_to_gcs
# ═══════════════════════════════════════════════════════════

class TestUploadFilesToGcs:

    def _make_storage_mock(self):
        mock_blob = MagicMock()
        mock_bucket = MagicMock()
        mock_bucket.blob.return_value = mock_blob
        mock_client = MagicMock()
        mock_client.bucket.return_value = mock_bucket
        return mock_client, mock_bucket, mock_blob

    @patch("main.storage.Client")
    @patch("main.os.listdir", return_value=["eban.csv", "ekpo.csv", "eket.csv"])
    @patch("main.os.path.isdir", return_value=True)
    def test_uploads_all_csv_files(self, mock_isdir, mock_listdir, mock_client_cls):
        mock_client, mock_bucket, mock_blob = self._make_storage_mock()
        mock_client_cls.return_value = mock_client

        result = main.upload_files_to_gcs("test-bucket", "/data")

        assert len(result) == 3
        assert mock_blob.upload_from_filename.call_count == 3

    @patch("main.storage.Client")
    @patch("main.os.listdir", return_value=["eban.csv", "README.md", ".DS_Store", "ekpo.csv"])
    @patch("main.os.path.isdir", return_value=True)
    def test_skips_non_csv_files(self, mock_isdir, mock_listdir, mock_client_cls):
        mock_client, mock_bucket, mock_blob = self._make_storage_mock()
        mock_client_cls.return_value = mock_client

        result = main.upload_files_to_gcs("test-bucket", "/data")

        assert result == ["eban.csv", "ekpo.csv"]
        assert mock_blob.upload_from_filename.call_count == 2

    @patch("main.storage.Client")
    @patch("main.os.listdir", return_value=["eban.csv"])
    @patch("main.os.path.isdir", return_value=True)
    def test_uses_raw_prefix_in_gcs_path(self, mock_isdir, mock_listdir, mock_client_cls):
        mock_client, mock_bucket, mock_blob = self._make_storage_mock()
        mock_client_cls.return_value = mock_client

        main.upload_files_to_gcs("my-bucket", "/data")

        mock_bucket.blob.assert_called_once_with("raw/eban.csv")

    @patch("main.os.path.isdir", return_value=False)
    def test_raises_if_folder_not_found(self, mock_isdir):
        with pytest.raises(FileNotFoundError, match="no existe"):
            main.upload_files_to_gcs("bucket", "/nonexistent/path")

    @patch("main.storage.Client")
    @patch("main.os.listdir", return_value=["eban.csv"])
    @patch("main.os.path.isdir", return_value=True)
    def test_raises_on_gcs_error(self, mock_isdir, mock_listdir, mock_client_cls):
        from google.cloud.exceptions import GoogleCloudError
        mock_client, mock_bucket, mock_blob = self._make_storage_mock()
        mock_blob.upload_from_filename.side_effect = GoogleCloudError("GCS error")
        mock_client_cls.return_value = mock_client

        with pytest.raises(GoogleCloudError):
            main.upload_files_to_gcs("bucket", "/data")

    @patch("main.storage.Client")
    @patch("main.os.listdir", return_value=[])
    @patch("main.os.path.isdir", return_value=True)
    def test_returns_empty_list_when_no_csv(self, mock_isdir, mock_listdir, mock_client_cls):
        mock_client, _, _ = self._make_storage_mock()
        mock_client_cls.return_value = mock_client

        result = main.upload_files_to_gcs("bucket", "/data")
        assert result == []


# ═══════════════════════════════════════════════════════════
# load_csv_to_bigquery
# ═══════════════════════════════════════════════════════════

class TestLoadCsvToBigquery:

    def _make_bq_mock(self):
        mock_job = MagicMock()
        mock_job.result.return_value = None
        mock_table = MagicMock()
        mock_table.num_rows = 12
        mock_client = MagicMock()
        mock_client.load_table_from_uri.return_value = mock_job
        mock_client.get_table.return_value = mock_table
        return mock_client, mock_job

    @patch("main.bigquery.Client")
    def test_loads_valid_table_successfully(self, mock_client_cls):
        mock_client, mock_job = self._make_bq_mock()
        mock_client_cls.return_value = mock_client

        result = main.load_csv_to_bigquery("bucket", "eban", "project", "dataset")

        mock_client.load_table_from_uri.assert_called_once()
        mock_job.result.assert_called_once()
        assert result == mock_job

    @patch("main.bigquery.Client")
    def test_uses_correct_gcs_uri(self, mock_client_cls):
        mock_client, _ = self._make_bq_mock()
        mock_client_cls.return_value = mock_client

        main.load_csv_to_bigquery("my-bucket", "ekpo", "my-project", "my-dataset")

        call_args = mock_client.load_table_from_uri.call_args
        assert call_args[0][0] == "gs://my-bucket/raw/ekpo.csv"
        assert "my-project.my-dataset.ekpo" in call_args[0][1]

    def test_raises_for_unknown_table(self):
        with pytest.raises(ValueError, match="Schema no definido"):
            main.load_csv_to_bigquery("bucket", "tabla_inexistente", "project", "dataset")

    @patch("main.bigquery.Client")
    def test_raises_when_load_job_fails(self, mock_client_cls):
        mock_client, mock_job = self._make_bq_mock()
        mock_job.result.side_effect = Exception("BQ job failed")
        mock_client_cls.return_value = mock_client

        with pytest.raises(Exception, match="BQ job failed"):
            main.load_csv_to_bigquery("bucket", "eban", "project", "dataset")

    @patch("main.bigquery.Client")
    def test_loads_all_three_valid_tables(self, mock_client_cls):
        mock_client, _ = self._make_bq_mock()
        mock_client_cls.return_value = mock_client

        for table in ["eban", "ekpo", "eket"]:
            main.load_csv_to_bigquery("bucket", table, "project", "dataset")

        assert mock_client.load_table_from_uri.call_count == 3


# ═══════════════════════════════════════════════════════════
# run_pipeline
# ═══════════════════════════════════════════════════════════

class TestRunPipeline:

    @patch("main.load_csv_to_bigquery")
    @patch("main.upload_files_to_gcs", return_value=["eban.csv", "ekpo.csv", "eket.csv"])
    def test_pipeline_success_returns_200(self, mock_upload, mock_load):
        body, status = main.run_pipeline()
        assert status == 200
        result = json.loads(body)
        assert len(result["gcs_uploaded"]) == 3
        assert len(result["bq_loaded"]) == 3
        assert result["errors"] == []

    @patch("main.upload_files_to_gcs", side_effect=Exception("GCS fail"))
    def test_pipeline_returns_500_on_gcs_failure(self, mock_upload):
        body, status = main.run_pipeline()
        assert status == 500
        result = json.loads(body)
        assert any("GCS" in e for e in result["errors"])

    @patch("main.load_csv_to_bigquery", side_effect=Exception("BQ fail"))
    @patch("main.upload_files_to_gcs", return_value=["eban.csv"])
    def test_pipeline_returns_207_on_partial_bq_failure(self, mock_upload, mock_load):
        body, status = main.run_pipeline()
        assert status == 207
        result = json.loads(body)
        assert len(result["errors"]) > 0
        assert len(result["gcs_uploaded"]) > 0
