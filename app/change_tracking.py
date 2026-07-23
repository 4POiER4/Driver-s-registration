from sqlalchemy import update
from sqlalchemy.orm import Session

from .models import SystemState


def bump_revision(db: Session) -> None:
    """Atomically mark shared application data as changed."""
    state = db.get(SystemState, 1)
    if state is None:
        db.add(SystemState(id=1, revision=1))
        db.flush()
        return
    db.execute(
        update(SystemState)
        .where(SystemState.id == 1)
        .values(revision=SystemState.revision + 1)
    )
