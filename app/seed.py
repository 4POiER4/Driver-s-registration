from sqlalchemy import select

from .config import settings
from .database import Base, SessionLocal, engine
from .models import User, UserRole
from .security import hash_password


def seed() -> None:
    Base.metadata.create_all(engine)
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
