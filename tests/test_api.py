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


def test_waybill_form_and_template_export(responsible):
    driver_id = responsible.get("/api/drivers").json()[0]["id"]
    vehicle = responsible.post("/api/vehicles", json={
        "registration_number": "E856ET-7", "make_model": "GEELY EX5", "vin": "TESTVIN00000000001",
    })
    assert vehicle.status_code == 201
    today = date.today()
    payload = {
        "number": "PL-001", "waybill_date": today.isoformat(),
        "driver_id": driver_id, "vehicle_id": vehicle.json()["id"],
        "battery_capacity": 60, "departure_time": "08:15", "return_time": "17:30",
        "odometer_out": 1000, "odometer_in": 1085,
        "battery_out_percent": 100, "battery_in_percent": 30,
        "charged_kwh": 20.5, "charging_location": "Гараж",
        "actual_consumption": 18.2,
        "trips": [{
            "trip_date": today.isoformat(), "origin": "Минск", "destination": "Борисов",
            "distance_km": 85, "customer_name": "Заказчик",
        }],
    }
    response = responsible.post("/api/waybills", json=payload)
    assert response.status_code == 201
    waybill_id = response.json()["id"]
    payload["trips"][0]["destination"] = "Жодино"
    update = responsible.put(f"/api/waybills/{waybill_id}", json=payload)
    assert update.status_code == 200
    items = responsible.get("/api/waybills").json()
    assert items[0]["mileage"] == 85
    export = responsible.get(f"/api/waybills/{waybill_id}/export")
    assert export.status_code == 200
    workbook = load_workbook(BytesIO(export.content), data_only=False)
    sheet = workbook.active
    assert sheet["L5"].value == "PL-001"
    assert "GEELY EX5" in sheet["H8"].value
    assert sheet["A23"].value == "08:15"
    assert sheet["F23"].value == 85
    assert sheet["G23"].value == 1
    assert sheet["G23"].number_format == "0%"
    assert sheet["D33"].value == "Минск"
    assert sheet["H33"].value == "Жодино"
    assert str(sheet.print_area) == "'Лист1'!$A$1:$Z$48"
