from datetime import date, timedelta
from io import BytesIO

from app.notifications import document_status
from openpyxl import load_workbook


def test_notification_thresholds():
    today = date.today()
    assert document_status(today + timedelta(days=61))[0] == "ok"
    assert document_status(today + timedelta(days=60))[0] == "warning"
    assert document_status(today + timedelta(days=31))[0] == "warning"
    assert document_status(today + timedelta(days=30))[0] == "critical"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert "Контроль автопарка" in client.get("/").text


def test_checker_cannot_create(client):
    assert client.post("/api/auth/login", json={"username": "checker", "password": "checker12345"}).status_code == 200
    response = client.post("/api/drivers", json={"full_name": "Иванов Иван"})
    assert response.status_code == 403
    export = client.get("/api/documents/export")
    assert export.status_code == 200
    assert export.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    workbook = load_workbook(BytesIO(export.content))
    assert workbook.sheetnames == ["Техосмотры", "Страховки авто", "Медсправки", "Удостоверения"]


def test_full_document_flow(responsible):
    driver = responsible.post("/api/drivers", json={"full_name": "Петров Пётр", "personnel_number": "T-001"})
    assert driver.status_code == 201
    driver_id = driver.json()["id"]
    today = date.today()
    document = responsible.post("/api/documents", json={
        "document_type": "medical_certificate",
        "driver_id": driver_id,
        "valid_from": today.isoformat(),
        "valid_until": (today + timedelta(days=5)).isoformat(),
        "number": "МС-100",
    })
    assert document.status_code == 201
    documents = responsible.get("/api/documents").json()
    assert documents[0]["status"] == "critical"
    notifications = responsible.get("/api/notifications").json()
    assert len(notifications) == 1
    assert "Медицинская справка" in notifications[0]["message"]


def test_invalid_vehicle_document_for_driver(responsible):
    driver_id = responsible.get("/api/drivers").json()[0]["id"]
    today = date.today()
    response = responsible.post("/api/documents", json={
        "document_type": "tech_inspection",
        "driver_id": driver_id,
        "valid_from": today.isoformat(),
        "valid_until": (today + timedelta(days=30)).isoformat(),
    })
    assert response.status_code == 422
