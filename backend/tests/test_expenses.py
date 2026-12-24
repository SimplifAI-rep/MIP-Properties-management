from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.database import Base
from app.main import app
from app.services.holding import ensure_unassigned_holding
from app.services.seed import PROPERTY_ROTHSCHILD_ID, seed_reference_data, seed_sample_expenses


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    seed_reference_data(session)
    seed_sample_expenses(session)
    yield session
    session.close()


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_list_expenses_returns_seeded_data(client):
    response = client.get("/api/v1/expenses")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 6
    assert len(body["items"]) == 6
    assert body["items"][0]["property_name"]


def test_filter_expenses_by_category(client):
    response = client.get("/api/v1/expenses?category=utilities")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert all(item["category"] == "utilities" for item in body["items"])


def test_filter_expenses_by_source(client):
    response = client.get("/api/v1/expenses?source=standing_order")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert all(item["source"] == "standing_order" for item in body["items"])


def test_expense_summary(client):
    response = client.get("/api/v1/expenses/summary")
    assert response.status_code == 200
    body = response.json()
    assert body["expense_count"] == 6
    assert Decimal(body["total_amount"]) > 0
    assert len(body["by_category"]) >= 3


def test_create_manual_expense(client):
    response = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-03-10",
            "amount": "350.00",
            "category": "maintenance",
            "source": "manual_owner",
            "payment_method": "owner_personal",
            "description": "Owner-paid locksmith",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["category"] == "maintenance"
    assert body["source"] == "manual_owner"
    assert body["property_name"] == "Rothschild 12"
    assert body.get("transaction_ref")
    assert body["transaction_ref"].startswith("20260310-")


def test_create_expense_allows_free_text_category(client):
    response = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-03-10",
            "amount": "100.00",
            "category": "plumber",
            "source": "manual_owner",
            "payment_method": "owner_personal",
        },
    )
    assert response.status_code == 201
    assert response.json()["category"] == "plumber"


def test_create_expense_rejects_unassigned_property(client, db):
    holding = ensure_unassigned_holding(db)
    db.commit()
    response = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(holding.id),
            "transaction_date": "2026-03-10",
            "amount": "10.00",
            "category": "maintenance",
            "source": "manual_company",
            "payment_method": "company_account",
        },
    )
    assert response.status_code == 400
    assert "UNASSIGNED" in response.json()["detail"]


def test_create_expense_rejects_non_positive_amount(client):
    response = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-03-10",
            "amount": "0",
            "category": "maintenance",
            "source": "manual_owner",
            "payment_method": "owner_personal",
        },
    )
    assert response.status_code == 422


def test_expense_summary_with_date_filter(client):
    all_time = client.get("/api/v1/expenses/summary").json()
    filtered = client.get(
        "/api/v1/expenses/summary",
        params={"date_from": "2099-01-01", "date_to": "2099-12-31"},
    )
    assert filtered.status_code == 200
    body = filtered.json()
    assert body["expense_count"] == 0
    assert Decimal(body["total_amount"]) == 0
    assert all_time["expense_count"] >= body["expense_count"]


def test_create_expense_allows_empty_source_and_returns_created_at(client):
    response = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-04-02",
            "amount": "25.00",
            "category": "maintenance",
            "source": "",
            "payment_method": "company_account",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source"] == ""
    assert body["created_at"]

    listed = client.get(
        "/api/v1/expenses",
        params={"sort_by": "created_at", "sort_dir": "asc"},
    )
    assert listed.status_code == 200
    assert listed.json()["items"][0]["created_at"]


def test_create_expense_he_she_paid_and_check(client):
    he_she = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-04-03",
            "amount": "40.00",
            "category": "maintenance",
            "source": "",
            "payment_method": "owner_personal",
            "paid_by_resident": True,
        },
    )
    assert he_she.status_code == 201, he_she.text
    he_she_body = he_she.json()
    assert he_she_body["paid_by_resident"] is True
    assert he_she_body["payment_method"] == "owner_personal"

    check = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-04-04",
            "amount": "55.00",
            "category": "maintenance",
            "source": "",
            "payment_method": "check",
        },
    )
    assert check.status_code == 201, check.text
    check_body = check.json()
    assert check_body["payment_method"] == "check"
    assert check_body["paid_by_resident"] is False

    updated = client.patch(
        f"/api/v1/expenses/{check_body['id']}",
        json={
            "payment_method": "owner_personal",
            "paid_by_resident": True,
            "paid_by_owner": False,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["paid_by_resident"] is True


def test_invoice_number_is_optional_on_expense_and_deposit(client):
    blank = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-04-05",
            "amount": "40.00",
            "category": "maintenance",
            "source": "",
            "payment_method": "cash",
        },
    )
    assert blank.status_code == 201, blank.text
    assert blank.json()["invoice_number"] is None

    created = client.post(
        "/api/v1/expenses",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-04-06",
            "amount": "41.00",
            "category": "maintenance",
            "source": "",
            "payment_method": "cash",
            "invoice_number": "  INV-100  ",
        },
    )
    assert created.status_code == 201, created.text
    expense_id = created.json()["id"]
    assert created.json()["invoice_number"] == "INV-100"

    cleared = client.patch(
        f"/api/v1/expenses/{expense_id}",
        json={"invoice_number": "  "},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["invoice_number"] is None

    deposit = client.post(
        "/api/v1/deposits",
        json={
            "property_id": str(PROPERTY_ROTHSCHILD_ID),
            "transaction_date": "2026-04-07",
            "amount": "80.00",
            "invoice_number": "RC-22",
        },
    )
    assert deposit.status_code == 201, deposit.text
    assert deposit.json()["invoice_number"] == "RC-22"

    deposit_cleared = client.patch(
        f"/api/v1/deposits/{deposit.json()['id']}",
        json={"invoice_number": ""},
    )
    assert deposit_cleared.status_code == 200, deposit_cleared.text
    assert deposit_cleared.json()["invoice_number"] is None
