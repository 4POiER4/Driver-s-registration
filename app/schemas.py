from datetime import date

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
