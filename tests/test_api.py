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


def test_change_revision_updates_only_after_success(responsible):
    before = responsible.get("/api/system/version").json()["revision"]
    created = responsible.post("/api/drivers", json={
        "full_name": "Проверка автообновления", "personnel_number": "AUTO-REFRESH-1",
    })
    assert created.status_code == 201
    after = responsible.get("/api/system/version").json()["revision"]
    assert after > before
    duplicate = responsible.post("/api/drivers", json={
        "full_name": "Ошибка автообновления", "personnel_number": "AUTO-REFRESH-1",
    })
    assert duplicate.status_code == 409
    assert responsible.get("/api/system/version").json()["revision"] == after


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


def test_car_and_bus_waybill_templates(responsible):
    driver_id = responsible.get("/api/drivers").json()[0]["id"]
    vehicle_id = responsible.get("/api/vehicles").json()[0]["id"]
    today = date.today()
    for waybill_type, number, expected_sheet in (
        ("car", "PL-CAR-001", "Путевой лист легкового служебн "),
        ("bus", "PL-BUS-001", "Путевой лист автобуса "),
    ):
        payload = {
            "number": number, "waybill_type": waybill_type,
            "waybill_date": today.isoformat(), "period_end": (today + timedelta(days=5)).isoformat(),
            "driver_id": driver_id, "vehicle_id": vehicle_id,
            "daily_records": [{
                "record_date": today.isoformat(), "departure_time": "07:30", "return_time": "18:15",
                "odometer_out": 2000, "odometer_in": 2050,
                "fuel_out_liters": 45, "fuel_in_liters": 18, "refueled_liters": 10,
                "normative_consumption": 7.5, "actual_consumption": 8, "fuel_difference": 0.5,
            }],
            "trips": [{
                "trip_date": today.isoformat(), "origin": "Минск", "destination": "Молодечно",
                "distance_km": 50, "customer_name": "Заказчик", "calculation_note": "Служебная поездка",
            }],
        }
        created = responsible.post("/api/waybills", json=payload)
        assert created.status_code == 201
        export = responsible.get(f"/api/waybills/{created.json()['id']}/export")
        assert export.status_code == 200
        workbook = load_workbook(BytesIO(export.content), data_only=False)
        sheet = workbook.active
        assert sheet.title == expected_sheet
        assert sheet["M1"].value == number
        assert "за период с" in sheet["H5"].value
        assert sheet["B13"].value == "07:30"
        assert sheet["G13"].value == 50
        assert sheet["H13"].value == 45
        assert sheet["B34"].value == "Минск"
        assert sheet["G34"].value == "Молодечно"
        assert sheet["K34"].value == 50


def test_document_number_is_globally_unique(responsible):
    first = responsible.post("/api/drivers", json={"full_name": "Уникальный Первый", "personnel_number": "UNQ-1"})
    second = responsible.post("/api/drivers", json={"full_name": "Уникальный Второй", "personnel_number": "UNQ-2"})
    assert first.status_code == 201
    assert second.status_code == 201
    today = date.today()
    document = {
        "document_type": "medical_certificate", "driver_id": first.json()["id"],
        "valid_from": today.isoformat(), "valid_until": (today + timedelta(days=365)).isoformat(),
        "number": "DOC-UNIQUE-001",
    }
    assert responsible.post("/api/documents", json=document).status_code == 201
    document["driver_id"] = second.json()["id"]
    document["number"] = "  doc-unique-001  "
    duplicate = responsible.post("/api/documents", json=document)
    assert duplicate.status_code == 409
    assert "номером" in duplicate.json()["detail"]


def test_driver_and_vehicle_can_be_deleted_without_losing_waybill(responsible):
    driver = responsible.post("/api/drivers", json={"full_name": "Исторический Водитель", "personnel_number": "HIST-1"})
    vehicle = responsible.post("/api/vehicles", json={
        "registration_number": "HIST-001", "make_model": "Исторический автомобиль", "vin": "HISTVIN0000000001",
    })
    assert driver.status_code == 201
    assert vehicle.status_code == 201
    today = date.today()
    license_document = responsible.post("/api/documents", json={
        "document_type": "driver_license", "driver_id": driver.json()["id"],
        "valid_from": today.isoformat(), "valid_until": (today + timedelta(days=365)).isoformat(),
        "number": "HIST-LICENSE-001",
    })
    assert license_document.status_code == 201
    waybill = responsible.post("/api/waybills", json={
        "number": "HIST-WAYBILL-001", "waybill_type": "electric", "waybill_date": today.isoformat(),
        "driver_id": driver.json()["id"], "vehicle_id": vehicle.json()["id"],
    })
    assert waybill.status_code == 201
    assert responsible.delete(f"/api/drivers/{driver.json()['id']}").status_code == 200
    assert responsible.delete(f"/api/vehicles/{vehicle.json()['id']}").status_code == 200
    stored = next(item for item in responsible.get("/api/waybills").json() if item["id"] == waybill.json()["id"])
    assert stored["driver_id"] is None
    assert stored["vehicle_id"] is None
    assert stored["driver_name"] == "Исторический Водитель"
    assert "HIST-001" in stored["vehicle_name"]
    export = responsible.get(f"/api/waybills/{waybill.json()['id']}/export")
    assert export.status_code == 200
    sheet = load_workbook(BytesIO(export.content), data_only=False).active
    assert sheet["J13"].value == "Исторический Водитель"
    assert sheet["U13"].value == "HIST-LICENSE-001"
    assert "HIST-001" in sheet["H8"].value
