"""
Tests unitarios de calidad de datos para los archivos CSV de procurement.

Validan:
- Columnas requeridas presentes
- Sin valores nulos en claves primarias
- Valores numéricos positivos
- Formatos de fecha válidos
- Integridad referencial entre tablas (EBAN → EKPO → EKET)
- Monedas válidas
- Rangos lógicos en cantidades
"""
import os
import pytest
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(__file__), "../../data")
VALID_CURRENCIES = {"USD", "EUR", "MXN", "GBP", "JPY", "CAD"}


# ═══════════════════════════════════════════════════════════
# EBAN — Solicitudes de Pedido
# ═══════════════════════════════════════════════════════════

class TestEbanQuality:

    REQUIRED_COLS = {"BANFN", "BNFPO", "MATNR", "WERKS", "BEDAT", "MENGE"}

    def test_required_columns_present(self, eban_df):
        missing = self.REQUIRED_COLS - set(eban_df.columns)
        assert not missing, f"Columnas faltantes en EBAN: {missing}"

    def test_primary_key_not_null(self, eban_df):
        assert eban_df["BANFN"].notna().all(), "BANFN tiene nulos"
        assert eban_df["BNFPO"].notna().all(), "BNFPO tiene nulos"

    def test_primary_key_unique(self, eban_df):
        dupes = eban_df.duplicated(subset=["BANFN", "BNFPO"])
        assert not dupes.any(), f"Claves duplicadas en EBAN: {eban_df[dupes][['BANFN','BNFPO']].to_dict()}"

    def test_quantity_is_positive(self, eban_df):
        assert (eban_df["MENGE"] > 0).all(), "MENGE debe ser > 0"

    def test_date_format_valid(self, eban_df):
        dates = pd.to_datetime(eban_df["BEDAT"], errors="coerce")
        invalid = eban_df[dates.isna()]["BEDAT"]
        assert invalid.empty, f"Fechas inválidas en EBAN.BEDAT: {invalid.tolist()}"

    def test_dates_after_year_2000(self, eban_df):
        dates = pd.to_datetime(eban_df["BEDAT"])
        assert (dates.dt.year >= 2000).all(), "Hay fechas anteriores al 2000"

    def test_no_empty_matnr(self, eban_df):
        assert eban_df["MATNR"].notna().all(), "MATNR tiene nulos"
        assert (eban_df["MATNR"].str.strip() != "").all(), "MATNR tiene strings vacíos"

    def test_at_least_one_row(self, eban_df):
        assert len(eban_df) >= 1, "EBAN está vacío"


# ═══════════════════════════════════════════════════════════
# EKPO — Órdenes de Compra
# ═══════════════════════════════════════════════════════════

class TestEkpoQuality:

    REQUIRED_COLS = {"EBELN", "EBELP", "BANFN", "BNFPO", "MATNR", "NETWR", "LIFNR", "BEDAT", "WAERS"}

    def test_required_columns_present(self, ekpo_df):
        missing = self.REQUIRED_COLS - set(ekpo_df.columns)
        assert not missing, f"Columnas faltantes en EKPO: {missing}"

    def test_primary_key_not_null(self, ekpo_df):
        assert ekpo_df["EBELN"].notna().all(), "EBELN tiene nulos"
        assert ekpo_df["EBELP"].notna().all(), "EBELP tiene nulos"

    def test_primary_key_unique(self, ekpo_df):
        dupes = ekpo_df.duplicated(subset=["EBELN", "EBELP"])
        assert not dupes.any(), f"Claves duplicadas en EKPO"

    def test_net_value_is_positive(self, ekpo_df):
        assert (ekpo_df["NETWR"] > 0).all(), "NETWR debe ser > 0"

    def test_currency_is_valid(self, ekpo_df):
        invalid = ekpo_df[~ekpo_df["WAERS"].isin(VALID_CURRENCIES)]["WAERS"]
        assert invalid.empty, f"Monedas inválidas en EKPO: {invalid.unique().tolist()}"

    def test_date_format_valid(self, ekpo_df):
        dates = pd.to_datetime(ekpo_df["BEDAT"], errors="coerce")
        assert dates.notna().all(), "Fechas inválidas en EKPO.BEDAT"

    def test_vendor_not_null(self, ekpo_df):
        assert ekpo_df["LIFNR"].notna().all(), "LIFNR (proveedor) tiene nulos"

    def test_at_least_one_row(self, ekpo_df):
        assert len(ekpo_df) >= 1


# ═══════════════════════════════════════════════════════════
# EKET — Fechas de Entrega
# ═══════════════════════════════════════════════════════════

class TestEketQuality:

    REQUIRED_COLS = {"EBELN", "EBELP", "EINDT", "MENGE", "WEMNG"}

    def test_required_columns_present(self, eket_df):
        missing = self.REQUIRED_COLS - set(eket_df.columns)
        assert not missing, f"Columnas faltantes en EKET: {missing}"

    def test_primary_key_not_null(self, eket_df):
        assert eket_df["EBELN"].notna().all(), "EBELN tiene nulos"
        assert eket_df["EBELP"].notna().all(), "EBELP tiene nulos"

    def test_scheduled_quantity_positive(self, eket_df):
        assert (eket_df["MENGE"] > 0).all(), "MENGE debe ser > 0"

    def test_delivered_quantity_non_negative(self, eket_df):
        assert (eket_df["WEMNG"] >= 0).all(), "WEMNG no puede ser negativo"

    def test_delivered_not_greater_than_double_scheduled(self, eket_df):
        # Sobreentrega de más del 200% es sospechosa
        ratio = eket_df["WEMNG"] / eket_df["MENGE"]
        assert (ratio <= 2.0).all(), "WEMNG es más del doble de MENGE (posible error)"

    def test_date_format_valid(self, eket_df):
        dates = pd.to_datetime(eket_df["EINDT"], errors="coerce")
        assert dates.notna().all(), "Fechas inválidas en EKET.EINDT"

    def test_at_least_one_row(self, eket_df):
        assert len(eket_df) >= 1


# ═══════════════════════════════════════════════════════════
# Integridad referencial entre tablas
# ═══════════════════════════════════════════════════════════

class TestReferentialIntegrity:

    def test_ekpo_references_exist_in_eban(self, eban_df, ekpo_df):
        """Todas las solicitudes referenciadas en EKPO deben existir en EBAN."""
        eban_keys = set(zip(eban_df["BANFN"].astype(str), eban_df["BNFPO"].astype(str)))
        ekpo_refs = set(zip(ekpo_df["BANFN"].astype(str), ekpo_df["BNFPO"].astype(str)))
        orphans = ekpo_refs - eban_keys
        assert not orphans, f"EKPO referencia solicitudes que no existen en EBAN: {orphans}"

    def test_eket_references_exist_in_ekpo(self, ekpo_df, eket_df):
        """Todas las OC referenciadas en EKET deben existir en EKPO."""
        ekpo_keys = set(zip(ekpo_df["EBELN"].astype(str), ekpo_df["EBELP"].astype(str)))
        eket_refs = set(zip(eket_df["EBELN"].astype(str), eket_df["EBELP"].astype(str)))
        orphans = eket_refs - ekpo_keys
        assert not orphans, f"EKET referencia OC que no existen en EKPO: {orphans}"

    def test_eban_and_ekpo_share_same_materials(self, eban_df, ekpo_df):
        """Los materiales en EKPO deben ser un subconjunto de los de EBAN."""
        eban_materials = set(eban_df["MATNR"].dropna().str.strip())
        ekpo_materials = set(ekpo_df["MATNR"].dropna().str.strip())
        unknown = ekpo_materials - eban_materials
        assert not unknown, f"Materiales en EKPO no presentes en EBAN: {unknown}"

    def test_oc_date_after_requisition_date(self, eban_df, ekpo_df):
        """La fecha de OC debe ser >= a la fecha de la solicitud."""
        merged = ekpo_df.merge(
            eban_df[["BANFN", "BNFPO", "BEDAT"]],
            on=["BANFN", "BNFPO"],
            suffixes=("_oc", "_sp"),
        )
        merged["fecha_sp"] = pd.to_datetime(merged["BEDAT_sp"])
        merged["fecha_oc"] = pd.to_datetime(merged["BEDAT_oc"])
        violations = merged[merged["fecha_oc"] < merged["fecha_sp"]]
        assert violations.empty, (
            f"Hay OC con fecha anterior a la solicitud:\n"
            f"{violations[['EBELN','BEDAT_oc','BEDAT_sp']].to_string()}"
        )
