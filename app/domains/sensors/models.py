# app/domains/sensors/models.py
from sqlalchemy import String, Integer, Boolean, Column, ForeignKey
from sqlalchemy.orm import relationship
from app.db.base_class import Base


class Sensor(Base):
    __tablename__ = "sensors"

    id = Column(Integer, primary_key=True, index=True)
    child_id = Column(
        Integer,
        ForeignKey("children.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    name = Column(String, nullable=False)         # "Sensor AEFG"
    hardware_id = Column(String, unique=True, index=True)  # e.g. BLE MAC
    placement = Column(String, nullable=True)     # "Romper torso"
    is_active = Column(Boolean, default=True)

    child = relationship("Child", back_populates="sensors")
