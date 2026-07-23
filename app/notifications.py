from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .change_tracking import bump_revision
from .config import settings
from .models import Document, DocumentType, Notification

TYPE_LABELS = {
    DocumentType.TECH_INSPECTION: "Технический осмотр",
    DocumentType.VEHICLE_INSURANCE: "Страховка автомобиля",
    DocumentType.MEDICAL_CERTIFICATE: "Медицинская справка",
    DocumentType.DRIVER_LICENSE: "Водительское удостоверение",
}


def document_status(valid_until: date) -> tuple[str, int]:
    days = (valid_until - date.today()).days
    if days < 0:
        return "expired", days
    if days <= settings.critical_days:
        return "critical", days
    if days <= settings.warning_days:
        return "warning", days
    return "ok", days


def subject_name(document: Document) -> str:
    if document.vehicle:
        return f"{document.vehicle.registration_number} — {document.vehicle.make_model}"
    if document.driver:
        return document.driver.full_name
    return "Неизвестный объект"


def notification_message(document: Document, level: str, days: int) -> str:
    title = TYPE_LABELS[document.document_type]
    subject = subject_name(document)
    if level == "expired":
        timing = f"просрочен на {abs(days)} дн."
    elif days == 0:
        timing = "истекает сегодня"
    else:
        timing = f"истекает через {days} дн."
    return f"{title}: {subject} — {timing} ({document.valid_until.strftime('%d.%m.%Y')})"


def refresh_notifications(db: Session) -> None:
    changed = False
    documents = db.scalars(
        select(Document).options(joinedload(Document.driver), joinedload(Document.vehicle))
    ).all()
    for document in documents:
        level, days = document_status(document.valid_until)
        existing = db.scalar(select(Notification).where(Notification.document_id == document.id))
        if level == "ok":
            if existing:
                db.delete(existing)
                changed = True
            continue
        message = notification_message(document, level, days)
        if existing:
            if existing.level != level or existing.message != message:
                existing.level = level
                existing.message = message
                existing.is_read = False
                changed = True
        else:
            db.add(Notification(document_id=document.id, level=level, message=message))
            changed = True
    if changed:
        bump_revision(db)
    db.commit()
