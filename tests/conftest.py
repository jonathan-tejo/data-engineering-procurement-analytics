"""Fixtures compartidos entre todos los tests del proyecto."""
import os
import pytest
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(__file__), "../data")


@pytest.fixture(scope="session")
def eban_df():
    return pd.read_csv(os.path.join(DATA_DIR, "eban.csv"))


@pytest.fixture(scope="session")
def ekpo_df():
    return pd.read_csv(os.path.join(DATA_DIR, "ekpo.csv"))


@pytest.fixture(scope="session")
def eket_df():
    return pd.read_csv(os.path.join(DATA_DIR, "eket.csv"))
