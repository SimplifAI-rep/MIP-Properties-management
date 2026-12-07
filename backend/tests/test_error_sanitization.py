from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.errors import client_error_detail
from app.main import app


def test_client_error_detail_keeps_text_when_debug_on(monkeypatch):
    monkeypatch.setenv("DEBUG_ERRORS", "true")
    get_settings.cache_clear()
    detail = client_error_detail(RuntimeError("internal path C:/secret"), "Could not parse bank Excel.")
    assert "internal path" in detail
    get_settings.cache_clear()


def test_client_error_detail_hides_text_when_debug_off(monkeypatch):
    monkeypatch.setenv("DEBUG_ERRORS", "false")
    get_settings.cache_clear()
    detail = client_error_detail(RuntimeError("internal path C:/secret"), "Could not parse bank Excel.")
    assert detail == "Could not parse bank Excel."
    assert "secret" not in detail
    get_settings.cache_clear()


def test_parse_bank_balance_hides_unexpected_error(monkeypatch):
    monkeypatch.setenv("DEBUG_ERRORS", "false")
    get_settings.cache_clear()

    def boom(_content):
        raise RuntimeError("openpyxl exploded at C:/secret.xlsx")

    monkeypatch.setattr("app.api.v1.bank_settings.parse_bank_statement_balance", boom)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/bank-settings/parse-bank-balance",
            files={"file": ("bank.xlsx", b"not-an-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "Could not parse bank Excel."
    assert "secret" not in response.text
    get_settings.cache_clear()
