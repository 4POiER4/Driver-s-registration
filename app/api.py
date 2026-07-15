from datetime import date
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .database import get_db
from .dependencies import get_current_user, require_responsible
from .models import Document, Driver, Notification, User, Vehicle
from .notifications import TYPE_LABELS, document_status, refresh_notifications, subject_name
from .schemas import DocumentCreate, DriverCreate, LoginRequest, UserOut, VehicleCreate
from .security import create_access_token, verify_password

router = APIRouter(prefix="/api")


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
    item = Document(**data.model_dump(), updated_by_id=user.id)
    db.add(item)
    try: db.commit(); db.refresh(item)
    except IntegrityError: db.rollback(); raise HTTPException(409, "Документ этого типа для выбранного объекта уже существует")
    refresh_notifications(db)
    return {"id": item.id}


@router.put("/documents/{item_id}")
def update_document(item_id: int, data: DocumentCreate, db: Session = Depends(get_db), user: User = Depends(require_responsible)):
    item = db.get(Document, item_id)
    if not item: raise HTTPException(404, "Документ не найден")
    validate_document_reference(db, data, exclude_id=item_id)
    for key, value in data.model_dump().items(): setattr(item, key, value)
    item.updated_by_id = user.id
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409, "Документ этого типа для выбранного объекта уже существует")
    refresh_notifications(db); return {"ok": True}


@router.delete("/documents/{item_id}")
def delete_document(item_id: int, db: Session = Depends(get_db), _: User = Depends(require_responsible)):
    item = db.get(Document, item_id)
    if not item: raise HTTPException(404, "Документ не найден")
    db.delete(item); db.commit(); return {"ok": True}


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
