# app/domains/events/models.py
from sqlalchemy import (
    String,
    Integer,
    Column,
    ForeignKey,
    DateTime,
    Float,
)
from sqlalchemy.orm import relationship
from app.db.base_class import Base


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    child_id = Column(
        Integer,
        ForeignKey("children.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    type = Column(String, nullable=False)  # "medication", "seizure", "note"
    description = Column(String, nullable=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False)

    temperature = Column(Float, nullable=True)

    # medication specific
    medication_name = Column(String, nullable=True)
    medication_dose = Column(String, nullable=True)  # you store mg / ml / text

    # seizure specific
    seizure_duration_sec = Column(Integer, nullable=True)

    child = relationship("Child", back_populates="events")
