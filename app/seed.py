from sqlalchemy import inspect, select, text

from .config import settings
from .database import Base, SessionLocal, engine
from .models import User, UserRole
from .security import hash_password


def seed() -> None:
    Base.metadata.create_all(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("waybills")}
    migrations = {
        "waybill_type": "ALTER TABLE waybills ADD COLUMN waybill_type VARCHAR(20) NOT NULL DEFAULT 'electric'",
        "period_end": "ALTER TABLE waybills ADD COLUMN period_end DATE NULL",
    }
    with engine.begin() as connection:
        for column, statement in migrations.items():
            if column not in columns:
                connection.execute(text(statement))
    with SessionLocal() as db:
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
