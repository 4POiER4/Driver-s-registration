from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from .database import get_db
from .dependencies import get_current_user, require_responsible
from .models import Document, DocumentType, Driver, Notification, SystemState, User, Vehicle, Waybill, WaybillDailyRecord, WaybillTrip
from .notifications import TYPE_LABELS, document_status, refresh_notifications, subject_name
from .schemas import DocumentCreate, DriverCreate, LoginRequest, UserOut, VehicleCreate, WaybillCreate
from .security import create_access_token, verify_password

router = APIRouter(prefix="/api")
WAYBILL_TEMPLATES = {
    "electric": Path(__file__).resolve().parents[1] / "Путевой лист электромобиль.xlsx",
    "car": Path(__file__).resolve().parents[1] / "Путевой лист автомобиль.xlsx",
    "bus": Path(__file__).resolve().parents[1] / "Путевой лист автобус.xlsx",
}


def clean_optional(value: str | None) -> str | None:
    return value.strip() if value and value.strip() else None


def document_dict(document: Document) -> dict:
    status_name, days = document_status(document.valid_until)
    return {
        "id": document.id,
        "document_type": document.document_type.value,
        "type_label": TYPE_LABELS[document.document_type],
        "number": document.number,
        "valid_from": document.valid_from.isoformat(),
        "valid_until": document.valid_until.isoformat(),
        "notes": document.notes,
        "driver_id": document.driver_id,
        "vehicle_id": document.vehicle_id,
        "subject": subject_name(document),
        "status": status_name,
        "days_left": days,
    }


def waybill_dict(item: Waybill) -> dict:
    mileage = None
    if item.odometer_out is not None and item.odometer_in is not None:
        mileage = round(item.odometer_in - item.odometer_out, 2)
    elif item.daily_records:
        daily_mileage = [
            record.odometer_in - record.odometer_out
            for record in item.daily_records
            if record.odometer_out is not None and record.odometer_in is not None
        ]
        mileage = round(sum(daily_mileage), 2) if daily_mileage else None
    return {
        "id": item.id, "number": item.number, "waybill_type": item.waybill_type,
        "waybill_date": item.waybill_date.isoformat(),
        "period_end": item.period_end.isoformat() if item.period_end else None,
        "driver_id": item.driver_id,
        "driver_name": item.driver.full_name if item.driver else (item.driver_name_snapshot or "Удалённый водитель"),
        "vehicle_id": item.vehicle_id,
        "vehicle_name": (
            f"{item.vehicle.registration_number} — {item.vehicle.make_model}"
            if item.vehicle else (item.vehicle_name_snapshot or "Удалённый автомобиль")
        ),
        "battery_capacity": item.battery_capacity,
        "departure_time": item.departure_time.strftime("%H:%M") if item.departure_time else None,
        "return_time": item.return_time.strftime("%H:%M") if item.return_time else None,
        "odometer_out": item.odometer_out, "odometer_in": item.odometer_in, "mileage": mileage,
        "battery_out_percent": item.battery_out_percent, "battery_out_kwh": item.battery_out_kwh,
        "battery_in_percent": item.battery_in_percent, "battery_in_kwh": item.battery_in_kwh,
        "charged_percent": item.charged_percent, "charged_kwh": item.charged_kwh,
        "charging_location": item.charging_location, "actual_consumption": item.actual_consumption,
        "notes": item.notes,
        "trips": [{
            "trip_date": trip.trip_date.isoformat(), "origin": trip.origin,
            "destination": trip.destination, "distance_km": trip.distance_km,
            "customer_name": trip.customer_name, "calculation_note": trip.calculation_note,
        } for trip in item.trips],
        "daily_records": [{
            "record_date": record.record_date.isoformat(),
            "departure_time": record.departure_time.strftime("%H:%M") if record.departure_time else None,
            "return_time": record.return_time.strftime("%H:%M") if record.return_time else None,
            "odometer_out": record.odometer_out, "odometer_in": record.odometer_in,
            "fuel_out_liters": record.fuel_out_liters, "fuel_in_liters": record.fuel_in_liters,
            "refueled_liters": record.refueled_liters,
            "normative_consumption": record.normative_consumption,
            "actual_consumption": record.actual_consumption, "fuel_difference": record.fuel_difference,
        } for record in item.daily_records],
    }


def replace_waybill_trips(item: Waybill, data: WaybillCreate) -> None:
    item.trips.clear()
    for position, trip in enumerate(data.trips, 1):
        item.trips.append(WaybillTrip(position=position, **trip.model_dump()))


def replace_waybill_daily_records(item: Waybill, data: WaybillCreate) -> None:
    item.daily_records.clear()
    for position, record in enumerate(data.daily_records, 1):
        item.daily_records.append(WaybillDailyRecord(position=position, **record.model_dump()))


def validate_document_reference(db: Session, data: DocumentCreate, exclude_id: int | None = None) -> None:
    if data.driver_id and not db.get(Driver, data.driver_id):
        raise HTTPException(404, "Водитель не найден")
    if data.vehicle_id and not db.get(Vehicle, data.vehicle_id):
        raise HTTPException(404, "Автомобиль не найден")
    query = select(Document).where(Document.document_type == data.document_type)
    query = query.where(Document.driver_id == data.driver_id) if data.driver_id else query.where(Document.vehicle_id == data.vehicle_id)
    if exclude_id is not None:
        query = query.where(Document.id != exclude_id)
    if db.scalar(query):
        raise HTTPException(409, "Документ этого типа для выбранного объекта уже существует")
    normalized_number = clean_optional(data.number)
    if normalized_number:
        number_query = select(Document).where(
            func.lower(func.trim(Document.number)) == normalized_number.lower()
        )
        if exclude_id is not None:
            number_query = number_query.where(Document.id != exclude_id)
        if db.scalar(number_query):
            raise HTTPException(409, "Документ с таким номером уже существует")


@router.post("/auth/login")
def login(data: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == data.username, User.is_active.is_(True)))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    token = create_access_token(user.username)
    response.set_cookie("access_token", token, httponly=True, samesite="lax", max_age=8 * 60 * 60)
    return {"user": UserOut.model_validate(user)}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie("access_token")
    return {"ok": True}


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/system/version")
def system_version(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    state = db.get(SystemState, 1)
    return {"revision": state.revision if state else 0}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    refresh_notifications(db)
    documents = db.scalars(select(Document)).all()
    status_counts = {"ok": 0, "warning": 0, "critical": 0, "expired": 0}
    for document in documents:
        status_counts[document_status(document.valid_until)[0]] += 1
    return {
        "drivers": db.scalar(select(func.count()).select_from(Driver).where(Driver.is_active.is_(True))),
        "vehicles": db.scalar(select(func.count()).select_from(Vehicle).where(Vehicle.is_active.is_(True))),
        "documents": len(documents),
        "unread": db.scalar(select(func.count()).select_from(Notification).where(Notification.is_read.is_(False))),
        "statuses": status_counts,
    }


@router.get("/drivers")
def drivers(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    items = db.scalars(select(Driver).order_by(Driver.full_name)).all()
    return [{"id": x.id, "full_name": x.full_name, "personnel_number": x.personnel_number, "phone": x.phone, "is_active": x.is_active} for x in items]


@router.post("/drivers", status_code=201)
def create_driver(data: DriverCreate, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = Driver(full_name=data.full_name.strip(), personnel_number=clean_optional(data.personnel_number), phone=clean_optional(data.phone))
    db.add(item)
    try:
        db.commit(); db.refresh(item)
    except IntegrityError:
        db.rollback(); raise HTTPException(409, "Водитель с таким табельным номером уже существует")
    return {"id": item.id}


@router.put("/drivers/{item_id}")
def update_driver(item_id: int, data: DriverCreate, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = db.get(Driver, item_id)
    if not item: raise HTTPException(404, "Водитель не найден")
    item.full_name, item.personnel_number, item.phone = data.full_name.strip(), clean_optional(data.personnel_number), clean_optional(data.phone)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "Табельный номер уже используется")
    return {"ok": True}


@router.delete("/drivers/{item_id}")
def delete_driver(item_id: int, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = db.get(Driver, item_id)
    if not item: raise HTTPException(404, "Водитель не найден")
    license_document = db.scalar(select(Document).where(
        Document.driver_id == item_id, Document.document_type == DocumentType.DRIVER_LICENSE
    ))
    license_number = license_document.number if license_document and license_document.number else None
    for waybill in db.scalars(select(Waybill).where(Waybill.driver_id == item_id)).all():
        waybill.driver_name_snapshot = item.full_name
        waybill.driver_license_snapshot = license_number
        waybill.driver_id = None
    db.flush()
    db.delete(item); db.commit(); return {"ok": True}


@router.get("/vehicles")
def vehicles(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    items = db.scalars(select(Vehicle).order_by(Vehicle.registration_number)).all()
    return [{"id": x.id, "registration_number": x.registration_number, "make_model": x.make_model, "vin": x.vin, "is_active": x.is_active} for x in items]


@router.post("/vehicles", status_code=201)
def create_vehicle(data: VehicleCreate, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = Vehicle(registration_number=data.registration_number.strip().upper(), make_model=data.make_model.strip(), vin=clean_optional(data.vin))
    db.add(item)
    try: db.commit(); db.refresh(item)
    except IntegrityError: db.rollback(); raise HTTPException(409, "Госномер или VIN уже используется")
    return {"id": item.id}


@router.put("/vehicles/{item_id}")
def update_vehicle(item_id: int, data: VehicleCreate, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = db.get(Vehicle, item_id)
    if not item: raise HTTPException(404, "Автомобиль не найден")
    item.registration_number, item.make_model, item.vin = data.registration_number.strip().upper(), data.make_model.strip(), clean_optional(data.vin)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "Госномер или VIN уже используется")
    return {"ok": True}


@router.delete("/vehicles/{item_id}")
def delete_vehicle(item_id: int, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = db.get(Vehicle, item_id)
    if not item: raise HTTPException(404, "Автомобиль не найден")
    snapshot = f"{item.registration_number} — {item.make_model}"
    for waybill in db.scalars(select(Waybill).where(Waybill.vehicle_id == item_id)).all():
        waybill.vehicle_name_snapshot = snapshot
        waybill.vehicle_id = None
    db.flush()
    db.delete(item); db.commit(); return {"ok": True}


@router.get("/documents")
def documents(q: str = "", status: str = "", db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = select(Document).options(joinedload(Document.driver), joinedload(Document.vehicle)).order_by(Document.valid_until)
    if q:
        query = query.outerjoin(Document.driver).outerjoin(Document.vehicle).where(or_(Driver.full_name.contains(q), Vehicle.registration_number.contains(q), Document.number.contains(q)))
    items = [document_dict(x) for x in db.scalars(query).unique().all()]
    return [x for x in items if not status or x["status"] == status]


@router.get("/documents/export")
def export_documents(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    documents = db.scalars(
        select(Document)
        .options(joinedload(Document.driver), joinedload(Document.vehicle))
        .order_by(Document.document_type, Document.valid_until)
    ).unique().all()
    workbook = Workbook()
    workbook.remove(workbook.active)
    sheet_names = {
        "tech_inspection": "Техосмотры",
        "vehicle_insurance": "Страховки авто",
        "medical_certificate": "Медсправки",
        "driver_license": "Удостоверения",
    }
    headers = ["Объект", "Номер документа", "Действует с", "Действует по", "Статус", "Осталось дней", "Примечание"]
    status_labels = {"ok": "Действует", "warning": "Скоро истекает", "critical": "Критично", "expired": "Просрочено"}
    header_fill = PatternFill("solid", fgColor="2868E8")
    status_fills = {
        "ok": PatternFill("solid", fgColor="DDF3EA"),
        "warning": PatternFill("solid", fgColor="FFF0D6"),
        "critical": PatternFill("solid", fgColor="FFE4D9"),
        "expired": PatternFill("solid", fgColor="FADADD"),
    }
    grouped = {key: [] for key in sheet_names}
    for document in documents:
        grouped[document.document_type.value].append(document)
    for category, sheet_title in sheet_names.items():
        sheet = workbook.create_sheet(sheet_title)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:G{max(1, len(grouped[category]) + 1)}"
        sheet.append(headers)
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for document in grouped[category]:
            status_name, days = document_status(document.valid_until)
            sheet.append([
                subject_name(document), document.number or "", document.valid_from,
                document.valid_until, status_labels[status_name], days, document.notes or "",
            ])
            row = sheet.max_row
            sheet.cell(row, 3).number_format = "DD.MM.YYYY"
            sheet.cell(row, 4).number_format = "DD.MM.YYYY"
            sheet.cell(row, 5).fill = status_fills[status_name]
        for index, width in enumerate([34, 20, 15, 15, 20, 15, 42], 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.row_dimensions[1].height = 24
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    filename = f"documents_{date.today().isoformat()}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/documents", status_code=201)
def create_document(data: DocumentCreate, db: Session = Depends(get_db), user: User = Depends(require_responsible)):
    validate_document_reference(db, data)
    values = data.model_dump()
    values["number"] = clean_optional(data.number)
    item = Document(**values, updated_by_id=user.id)
    db.add(item)
    try: db.commit(); db.refresh(item)
    except IntegrityError: db.rollback(); raise HTTPException(409, "Номер документа или документ этого типа уже существует")
    refresh_notifications(db)
    return {"id": item.id}


@router.put("/documents/{item_id}")
def update_document(item_id: int, data: DocumentCreate, db: Session = Depends(get_db), user: User = Depends(require_responsible)):
    item = db.get(Document, item_id)
    if not item: raise HTTPException(404, "Документ не найден")
    validate_document_reference(db, data, exclude_id=item_id)
    for key, value in data.model_dump().items(): setattr(item, key, value)
    item.number = clean_optional(data.number)
    item.updated_by_id = user.id
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "Номер документа или документ этого типа уже существует")
    refresh_notifications(db); return {"ok": True}


@router.delete("/documents/{item_id}")
def delete_document(item_id: int, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = db.get(Document, item_id)
    if not item: raise HTTPException(404, "Документ не найден")
    db.delete(item); db.commit(); return {"ok": True}


@router.get("/waybills")
def list_waybills(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    items = db.scalars(
        select(Waybill)
        .options(joinedload(Waybill.driver), joinedload(Waybill.vehicle), selectinload(Waybill.trips), selectinload(Waybill.daily_records))
        .order_by(Waybill.waybill_date.desc(), Waybill.number.desc())
    ).unique().all()
    return [waybill_dict(item) for item in items]


def validate_waybill_references(db: Session, data: WaybillCreate) -> None:
    if not db.get(Driver, data.driver_id):
        raise HTTPException(404, "Водитель не найден")
    if not db.get(Vehicle, data.vehicle_id):
        raise HTTPException(404, "Автомобиль не найден")


def waybill_snapshots(db: Session, data: WaybillCreate) -> dict:
    driver = db.get(Driver, data.driver_id)
    vehicle = db.get(Vehicle, data.vehicle_id)
    license_document = db.scalar(select(Document).where(
        Document.driver_id == data.driver_id, Document.document_type == DocumentType.DRIVER_LICENSE
    ))
    return {
        "driver_name_snapshot": driver.full_name,
        "driver_license_snapshot": license_document.number if license_document else None,
        "vehicle_name_snapshot": f"{vehicle.registration_number} — {vehicle.make_model}",
    }


@router.post("/waybills", status_code=201)
def create_waybill(data: WaybillCreate, db: Session = Depends(get_db), user: User = Depends(require_responsible)):
    validate_waybill_references(db, data)
    if db.scalar(select(Waybill).where(Waybill.number == data.number)):
        raise HTTPException(409, "Путевой лист с таким номером уже существует")
    item = Waybill(
        **data.model_dump(exclude={"trips", "daily_records"}),
        **waybill_snapshots(db, data),
        updated_by_id=user.id,
    )
    replace_waybill_trips(item, data)
    replace_waybill_daily_records(item, data)
    db.add(item)
    try:
        db.commit()
        db.refresh(item)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Путевой лист с таким номером уже существует")
    return {"id": item.id}


@router.put("/waybills/{item_id}")
def update_waybill(item_id: int, data: WaybillCreate, db: Session = Depends(get_db), user: User = Depends(require_responsible)):
    item = db.scalar(select(Waybill).options(selectinload(Waybill.trips), selectinload(Waybill.daily_records)).where(Waybill.id == item_id))
    if not item:
        raise HTTPException(404, "Путевой лист не найден")
    validate_waybill_references(db, data)
    duplicate = db.scalar(select(Waybill).where(Waybill.number == data.number, Waybill.id != item_id))
    if duplicate:
        raise HTTPException(409, "Путевой лист с таким номером уже существует")
    try:
        for key, value in data.model_dump(exclude={"trips", "daily_records"}).items():
            setattr(item, key, value)
        for key, value in waybill_snapshots(db, data).items():
            setattr(item, key, value)
        item.updated_by_id = user.id
        item.trips.clear()
        item.daily_records.clear()
        db.flush()
        replace_waybill_trips(item, data)
        replace_waybill_daily_records(item, data)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Не удалось обновить путевой лист из-за конфликта данных")
    return {"ok": True}


@router.delete("/waybills/{item_id}")
def delete_waybill(item_id: int, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = db.get(Waybill, item_id)
    if not item:
        raise HTTPException(404, "Путевой лист не найден")
    db.delete(item)
    db.commit()
    return {"ok": True}


def duty_duration(record_date: date, departure, returned) -> str:
    if not departure or not returned:
        return ""
    start = datetime.combine(record_date, departure)
    end = datetime.combine(record_date, returned)
    if end < start:
        end += timedelta(days=1)
    minutes = int((end - start).total_seconds() // 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def historical_driver_name(item: Waybill) -> str:
    return item.driver.full_name if item.driver else (item.driver_name_snapshot or "Удалённый водитель")


def historical_vehicle_name(item: Waybill) -> str:
    if item.vehicle:
        return f"{item.vehicle.make_model}  {item.vehicle.registration_number}"
    return item.vehicle_name_snapshot or "Удалённый автомобиль"


def fill_electric_waybill(sheet, item: Waybill, license_number: str) -> None:
    sheet["L5"] = item.number
    sheet["I6"] = item.waybill_date
    sheet["I6"].number_format = "DD.MM.YYYY"
    sheet["H8"] = f"Электромобиль  {historical_vehicle_name(item)}"
    sheet["H11"] = f"Емкость батареи                {item.battery_capacity:.2f}  КВт/ч"
    sheet["J13"] = historical_driver_name(item)
    sheet["U13"] = license_number
    sheet["A23"] = item.departure_time.strftime("%H:%M") if item.departure_time else ""
    sheet["B23"] = item.return_time.strftime("%H:%M") if item.return_time else ""
    sheet["C23"] = duty_duration(item.waybill_date, item.departure_time, item.return_time)
    sheet["D23"] = item.odometer_out
    sheet["E23"] = item.odometer_in
    sheet["F23"] = (item.odometer_in - item.odometer_out) if item.odometer_in is not None and item.odometer_out is not None else None
    sheet["G23"] = item.battery_out_percent / 100 if item.battery_out_percent is not None else None
    sheet["H23"] = item.battery_out_kwh
    sheet["I23"] = item.battery_in_percent / 100 if item.battery_in_percent is not None else None
    sheet["J23"] = item.battery_in_kwh
    charged_parts = []
    if item.charged_percent is not None:
        charged_parts.append(f"{item.charged_percent:g}%")
    if item.charged_kwh is not None:
        charged_parts.append(f"{item.charged_kwh:g} кВт/ч")
    sheet["K23"] = " / ".join(charged_parts)
    sheet["L23"] = item.charging_location or ""
    sheet["M23"] = item.actual_consumption
    for position, row in enumerate(range(33, 46), 1):
        sheet[f"A{row}"] = position
        for column in ("B", "D", "H", "L", "N", "S"):
            sheet[f"{column}{row}"] = ""
    for row, trip in zip(range(33, 46), item.trips):
        sheet[f"B{row}"] = trip.trip_date
        sheet[f"B{row}"].number_format = "DD.MM"
        sheet[f"D{row}"] = trip.origin
        sheet[f"H{row}"] = trip.destination
        sheet[f"L{row}"] = trip.distance_km
        sheet[f"N{row}"] = trip.customer_name or ""
        sheet[f"S{row}"] = trip.calculation_note or ""
    sheet.print_area = "A1:Z48"


def fill_fuel_waybill(sheet, item: Waybill, license_number: str) -> None:
    period_end = item.period_end or item.waybill_date
    sheet["M1"] = item.number
    sheet["A5"] = 'РУП "Белнипиэнергопром"'
    sheet["H5"] = f"за период с {item.waybill_date.strftime('%d.%m.%Y')} по {period_end.strftime('%d.%m.%Y')}"
    sheet["O2"] = f"Автомобиль  {historical_vehicle_name(item)}"
    sheet["O5"] = f"Водитель  {historical_driver_name(item)}"
    sheet["O8"] = f"Водительское удостоверение  {license_number}"
    for row in range(13, 28):
        for column in ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "L", "M", "N"):
            sheet[f"{column}{row}"] = ""
    for row, record in zip(range(13, 28), item.daily_records):
        sheet[f"A{row}"] = record.record_date
        sheet[f"A{row}"].number_format = "DD.MM"
        sheet[f"B{row}"] = record.departure_time.strftime("%H:%M") if record.departure_time else ""
        sheet[f"C{row}"] = record.return_time.strftime("%H:%M") if record.return_time else ""
        sheet[f"D{row}"] = duty_duration(record.record_date, record.departure_time, record.return_time)
        sheet[f"E{row}"] = record.odometer_out
        sheet[f"F{row}"] = record.odometer_in
        sheet[f"G{row}"] = (record.odometer_in - record.odometer_out) if record.odometer_in is not None and record.odometer_out is not None else None
        sheet[f"H{row}"] = record.fuel_out_liters
        sheet[f"I{row}"] = record.fuel_in_liters
        sheet[f"J{row}"] = record.refueled_liters
        sheet[f"L{row}"] = record.normative_consumption
        sheet[f"M{row}"] = record.actual_consumption
        difference = record.fuel_difference
        if difference is None and record.actual_consumption is not None and record.normative_consumption is not None:
            difference = record.actual_consumption - record.normative_consumption
        sheet[f"N{row}"] = difference
    for row in range(34, 56):
        for column in ("A", "B", "G", "K", "N", "S"):
            sheet[f"{column}{row}"] = ""
    for row, trip in zip(range(34, 56), item.trips):
        sheet[f"A{row}"] = trip.trip_date
        sheet[f"A{row}"].number_format = "DD.MM"
        sheet[f"B{row}"] = trip.origin
        sheet[f"G{row}"] = trip.destination
        sheet[f"K{row}"] = trip.distance_km
        sheet[f"N{row}"] = trip.customer_name or ""
        sheet[f"S{row}"] = trip.calculation_note or ""
    sheet.print_area = "A1:W56"


@router.get("/waybills/{item_id}/export")
def export_waybill(item_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    item = db.scalar(
        select(Waybill)
        .options(joinedload(Waybill.driver), joinedload(Waybill.vehicle), selectinload(Waybill.trips), selectinload(Waybill.daily_records))
        .where(Waybill.id == item_id)
    )
    if not item:
        raise HTTPException(404, "Путевой лист не найден")
    template = WAYBILL_TEMPLATES.get(item.waybill_type)
    if not template or not template.exists():
        raise HTTPException(500, "Шаблон путевого листа не найден")
    workbook = load_workbook(template)
    sheet = workbook.active
    license_document = None
    if item.driver_id is not None:
        license_document = db.scalar(select(Document).where(
            Document.driver_id == item.driver_id, Document.document_type == DocumentType.DRIVER_LICENSE
        ))
    license_number = (
        license_document.number if license_document and license_document.number
        else (item.driver_license_snapshot or "")
    )
    if item.waybill_type == "electric":
        fill_electric_waybill(sheet, item, license_number)
    else:
        fill_fuel_waybill(sheet, item, license_number)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 1
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    filename = f"waybill_{item.waybill_type}_{item.number}_{item.waybill_date.isoformat()}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    refresh_notifications(db)
    items = db.scalars(select(Notification).order_by(Notification.is_read, Notification.created_at.desc())).all()
    return [{"id": x.id, "document_id": x.document_id, "level": x.level, "message": x.message, "is_read": x.is_read, "created_at": x.created_at.isoformat()} for x in items]


@router.post("/notifications/{item_id}/read")
def read_notification(item_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    item = db.get(Notification, item_id)
    if not item: raise HTTPException(404, "Уведомление не найдено")
    item.is_read = True; db.commit(); return {"ok": True}


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    for item in db.scalars(select(Notification).where(Notification.is_read.is_(False))): item.is_read = True
    db.commit(); return {"ok": True}
