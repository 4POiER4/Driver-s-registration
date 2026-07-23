from sqlalchemy import inspect, select, text

from .config import settings
from .database import Base, SessionLocal, engine
from .models import SystemState, User, UserRole
from .security import hash_password


def seed() -> None:
    Base.metadata.create_all(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("waybills")}
    migrations = {
        "waybill_type": "ALTER TABLE waybills ADD COLUMN waybill_type VARCHAR(20) NOT NULL DEFAULT 'electric'",
        "period_end": "ALTER TABLE waybills ADD COLUMN period_end DATE NULL",
        "driver_name_snapshot": "ALTER TABLE waybills ADD COLUMN driver_name_snapshot VARCHAR(180) NULL",
        "driver_license_snapshot": "ALTER TABLE waybills ADD COLUMN driver_license_snapshot VARCHAR(100) NULL",
        "vehicle_name_snapshot": "ALTER TABLE waybills ADD COLUMN vehicle_name_snapshot VARCHAR(220) NULL",
    }
    with engine.begin() as connection:
        for column, statement in migrations.items():
            if column not in columns:
                connection.execute(text(statement))
        if engine.dialect.name == "mysql":
            current = {column["name"]: column for column in inspect(engine).get_columns("waybills")}
            if not current["driver_id"]["nullable"]:
                connection.execute(text("ALTER TABLE waybills MODIFY COLUMN driver_id INT NULL"))
            if not current["vehicle_id"]["nullable"]:
                connection.execute(text("ALTER TABLE waybills MODIFY COLUMN vehicle_id INT NULL"))
    with SessionLocal() as db:
        if not db.get(SystemState, 1):
            db.add(SystemState(id=1, revision=0))
        accounts = [
            (settings.admin_username, "Ответственный за автопарк", settings.admin_password, UserRole.RESPONSIBLE),
            (settings.checker_username, "Проверяющий", settings.checker_password, UserRole.CHECKER),
        ]
        for username, full_name, password, role in accounts:
            if not db.scalar(select(User).where(User.username == username)):
                db.add(User(username=username, full_name=full_name, password_hash=hash_password(password), role=role))
        db.commit()


if __name__ == "__main__":
    seed()
