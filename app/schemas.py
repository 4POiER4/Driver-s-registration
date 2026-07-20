from datetime import date, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import DocumentType, UserRole


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: UserRole
    model_config = ConfigDict(from_attributes=True)


class DriverCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    personnel_number: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=50)


class VehicleCreate(BaseModel):
    registration_number: str = Field(min_length=2, max_length=30)
    make_model: str = Field(min_length=2, max_length=160)
    vin: str | None = Field(default=None, max_length=32)


class DocumentCreate(BaseModel):
    document_type: DocumentType
    number: str | None = Field(default=None, max_length=100)
    valid_from: date
    valid_until: date
    notes: str | None = None
    driver_id: int | None = None
    vehicle_id: int | None = None

    @model_validator(mode="after")
    def validate_subject_and_dates(self):
        vehicle_types = {DocumentType.TECH_INSPECTION, DocumentType.VEHICLE_INSURANCE}
        if self.valid_until < self.valid_from:
            raise ValueError("Дата окончания не может быть раньше даты начала")
        if self.document_type in vehicle_types:
            if not self.vehicle_id or self.driver_id:
                raise ValueError("Для документа автомобиля укажите только автомобиль")
        elif not self.driver_id or self.vehicle_id:
            raise ValueError("Для документа водителя укажите только водителя")
        return self


class NotificationOut(BaseModel):
    id: int
    document_id: int
    level: str
    message: str
    is_read: bool
    created_at: str


class WaybillTripInput(BaseModel):
    trip_date: date
    origin: str = Field(min_length=1, max_length=255)
    destination: str = Field(min_length=1, max_length=255)
    distance_km: float | None = Field(default=None, ge=0)
    customer_name: str | None = Field(default=None, max_length=180)
    calculation_note: str | None = Field(default=None, max_length=255)


class WaybillDailyInput(BaseModel):
    record_date: date
    departure_time: time | None = None
    return_time: time | None = None
    odometer_out: float | None = Field(default=None, ge=0)
    odometer_in: float | None = Field(default=None, ge=0)
    fuel_out_liters: float | None = Field(default=None, ge=0)
    fuel_in_liters: float | None = Field(default=None, ge=0)
    refueled_liters: float | None = Field(default=None, ge=0)
    normative_consumption: float | None = Field(default=None, ge=0)
    actual_consumption: float | None = Field(default=None, ge=0)
    fuel_difference: float | None = None

    @model_validator(mode="after")
    def validate_odometer(self):
        if self.odometer_out is not None and self.odometer_in is not None and self.odometer_in < self.odometer_out:
            raise ValueError("Конечное показание спидометра не может быть меньше начального")
        return self


class WaybillCreate(BaseModel):
    number: str = Field(min_length=1, max_length=50)
    waybill_type: Literal["electric", "car", "bus"] = "electric"
    waybill_date: date
    period_end: date | None = None
    driver_id: int
    vehicle_id: int
    battery_capacity: float = Field(default=60, gt=0)
    departure_time: time | None = None
    return_time: time | None = None
    odometer_out: float | None = Field(default=None, ge=0)
    odometer_in: float | None = Field(default=None, ge=0)
    battery_out_percent: float | None = Field(default=None, ge=0, le=100)
    battery_out_kwh: float | None = Field(default=None, ge=0)
    battery_in_percent: float | None = Field(default=None, ge=0, le=100)
    battery_in_kwh: float | None = Field(default=None, ge=0)
    charged_percent: float | None = Field(default=None, ge=0, le=100)
    charged_kwh: float | None = Field(default=None, ge=0)
    charging_location: str | None = Field(default=None, max_length=255)
    actual_consumption: float | None = Field(default=None, ge=0)
    notes: str | None = None
    trips: list[WaybillTripInput] = Field(default_factory=list, max_length=22)
    daily_records: list[WaybillDailyInput] = Field(default_factory=list, max_length=15)

    @model_validator(mode="after")
    def validate_readings(self):
        if self.odometer_out is not None and self.odometer_in is not None and self.odometer_in < self.odometer_out:
            raise ValueError("Показание одометра при возвращении не может быть меньше начального")
        if self.period_end is not None and self.period_end < self.waybill_date:
            raise ValueError("Конец периода не может быть раньше его начала")
        if self.waybill_type == "electric" and len(self.trips) > 13:
            raise ValueError("Для электромобиля предусмотрено не более 13 маршрутов")
        return self
