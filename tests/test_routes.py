import pytest
from app import create_app
from app.extensions import db as _db
from app.models import Event
from datetime import datetime, timezone, timedelta


@pytest.fixture
def app():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "INTERNAL_API_KEY": "test-key",
        "RESERVATION_TTL_MINUTES": 10,
    })
    with app.app_context():
        _db.create_all()
        _seed()
        yield app
        _db.drop_all()


def _seed():
    event = Event(
        name="Rock Festival",
        venue="Arena SP",
        event_date=datetime.now(timezone.utc) + timedelta(days=30),
        ticket_price=150.00,
        total_tickets=100,
        available_tickets=100,
        pending_tickets=0,
    )
    _db.session.add(event)
    _db.session.commit()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_headers():
    return {"X-Internal-Key": "test-key"}


def test_list_events(client):
    resp = client.get("/events/")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data) == 1
    assert data[0]["name"] == "Rock Festival"


def test_reserve_success(client, auth_headers):
    resp = client.post(
        "/events/1/reserve",
        json={"reservation_id": "uuid-001", "quantity": 2},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    assert resp.get_json()["status"] == "PENDING"


def test_reserve_insufficient_stock(client, auth_headers):
    resp = client.post(
        "/events/1/reserve",
        json={"reservation_id": "uuid-002", "quantity": 9999},
        headers=auth_headers,
    )
    assert resp.status_code == 409


def test_reserve_requires_auth(client):
    resp = client.post("/events/1/reserve", json={"reservation_id": "x", "quantity": 1})
    assert resp.status_code == 401


def test_confirm_reservation(client, auth_headers):
    client.post(
        "/events/1/reserve",
        json={"reservation_id": "uuid-003", "quantity": 1},
        headers=auth_headers,
    )
    resp = client.post("/reservations/uuid-003/confirm", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "CONFIRMED"


def test_cancel_reservation_restores_stock(client, auth_headers):
    client.post(
        "/events/1/reserve",
        json={"reservation_id": "uuid-004", "quantity": 5},
        headers=auth_headers,
    )
    client.post("/reservations/uuid-004/cancel", headers=auth_headers)

    resp = client.get("/events/1")
    assert resp.get_json()["available_tickets"] == 100
