import enum
from datetime import date, datetime, time, timezone

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UserRole(str, enum.Enum):
    RESPONSIBLE = "responsible"
    CHECKER = "checker"


class DocumentType(str, enum.Enum):
    TECH_INSPECTION = "tech_inspection"
    VEHICLE_INSURANCE = "vehicle_insurance"
    MEDICAL_CERTIFICATE = "medical_certificate"
    DRIVER_LICENSE = "driver_license"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Driver(Base):
    __tablename__ = "drivers"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(180), index=True)
    personnel_number: Mapped[str | None] = mapped_column(String(50), unique=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    documents: Mapped[list["Document"]] = relationship(back_populates="driver", cascade="all, delete-orphan")


class Vehicle(Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    make_model: Mapped[str] = mapped_column(String(160))
    vin: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    documents: Mapped[list["Document"]] = relationship(back_populates="vehicle", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("document_type", "driver_id", "vehicle_id", name="uq_subject_document"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_type: Mapped[DocumentType] = mapped_column(Enum(DocumentType), index=True)
    number: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date] = mapped_column(Date, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id", ondelete="CASCADE"), nullable=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=True)
    updated_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    driver: Mapped[Driver | None] = relationship(back_populates="documents")
    vehicle: Mapped[Vehicle | None] = relationship(back_populates="documents")
    updated_by: Mapped[User] = relationship()
    notifications: Mapped[list["Notification"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(20), index=True)
    message: Mapped[str] = mapped_column(String(500))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    document: Mapped[Document] = relationship(back_populates="notifications")


class Waybill(Base):
    __tablename__ = "waybills"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    waybill_type: Mapped[str] = mapped_column(String(20), default="electric", index=True)
    waybill_date: Mapped[date] = mapped_column(Date, index=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), index=True, nullable=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), index=True, nullable=True)
    driver_name_snapshot: Mapped[str | None] = mapped_column(String(180), nullable=True)
    driver_license_snapshot: Mapped[str | None] = mapped_column(String(100), nullable=True)
    vehicle_name_snapshot: Mapped[str | None] = mapped_column(String(220), nullable=True)
    battery_capacity: Mapped[float] = mapped_column(Float, default=60)
    departure_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    return_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    odometer_out: Mapped[float | None] = mapped_column(Float, nullable=True)
    odometer_in: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_out_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_out_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_in_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_in_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    charged_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    charged_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    charging_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actual_consumption: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    driver: Mapped[Driver | None] = relationship()
    vehicle: Mapped[Vehicle | None] = relationship()
    updated_by: Mapped[User] = relationship()
    trips: Mapped[list["WaybillTrip"]] = relationship(
        back_populates="waybill", cascade="all, delete-orphan", order_by="WaybillTrip.position"
    )
    daily_records: Mapped[list["WaybillDailyRecord"]] = relationship(
        back_populates="waybill", cascade="all, delete-orphan", order_by="WaybillDailyRecord.position"
    )


class WaybillTrip(Base):
    __tablename__ = "waybill_trips"
    __table_args__ = (UniqueConstraint("waybill_id", "position", name="uq_waybill_trip_position"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    waybill_id: Mapped[int] = mapped_column(ForeignKey("waybills.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    trip_date: Mapped[date] = mapped_column(Date)
    origin: Mapped[str] = mapped_column(String(255))
    destination: Mapped[str] = mapped_column(String(255))
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    customer_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    calculation_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    waybill: Mapped[Waybill] = relationship(back_populates="trips")


class WaybillDailyRecord(Base):
    __tablename__ = "waybill_daily_records"
    __table_args__ = (UniqueConstraint("waybill_id", "position", name="uq_waybill_daily_position"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    waybill_id: Mapped[int] = mapped_column(ForeignKey("waybills.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    record_date: Mapped[date] = mapped_column(Date)
    departure_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    return_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    odometer_out: Mapped[float | None] = mapped_column(Float, nullable=True)
    odometer_in: Mapped[float | None] = mapped_column(Float, nullable=True)
    fuel_out_liters: Mapped[float | None] = mapped_column(Float, nullable=True)
    fuel_in_liters: Mapped[float | None] = mapped_column(Float, nullable=True)
    refueled_liters: Mapped[float | None] = mapped_column(Float, nullable=True)
    normative_consumption: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_consumption: Mapped[float | None] = mapped_column(Float, nullable=True)
    fuel_difference: Mapped[float | None] = mapped_column(Float, nullable=True)
    waybill: Mapped[Waybill] = relationship(back_populates="daily_records")


class SystemState(Base):
    __tablename__ = "system_state"
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
