import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


@pytest.fixture
def client():
    with TestClient(create_app(make_settings())) as c:
        yield c


def test_health(client):
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["business"] == "Nafis go'zallik saloni"
    assert data["llm"] is False
    assert data["telegram"] is False


def test_demo_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Nafis go'zallik saloni" in r.text
    assert "api/ask" in r.text


def test_ask(client):
    r = client.post("/api/ask", json={"question": "Сколько стоит стрижка?"})
    assert r.status_code == 200
    data = r.json()
    assert data["answered_by"] == "rule"
    assert data["lang"] == "ru"
    assert data["fact_ids"] == ["item-1"]
    assert data["answer"].startswith("Женская стрижка: от 120 000 сум")


def test_ask_unknown_gives_phone_not_a_promise(client):
    data = client.post("/api/ask", json={"question": "Massaj bormi?"}).json()
    assert data["handed_over"] is True
    assert "+998 00 000 00 00" in data["answer"]


def test_ask_validation(client):
    assert client.post("/api/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/ask", json={"question": "x" * 1001}).status_code == 422


def test_rate_limit():
    with TestClient(create_app(make_settings(rate_limit_per_minute=2))) as c:
        codes = [c.post("/api/ask", json={"question": "Narxlar"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_api_token():
    with TestClient(create_app(make_settings(api_token="s3cret"))) as c:
        assert c.post("/api/ask", json={"question": "Narxlar"}).status_code == 401
        r = c.post(
            "/api/ask", json={"question": "Narxlar"}, headers={"Authorization": "Bearer s3cret"}
        )
        assert r.status_code == 200


def test_demo_page_can_be_turned_off():
    with TestClient(create_app(make_settings(demo_page=False))) as c:
        assert c.get("/").status_code == 404


def test_webhook_is_off_by_default(client):
    assert client.post("/telegram/webhook", json={}).status_code == 404
