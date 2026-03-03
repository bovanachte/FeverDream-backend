# app/domains/temperature/models.py
from sqlalchemy import Integer, Column, ForeignKey, DateTime, Float, String
from sqlalchemy.orm import relationship
from app.db.base_class import Base


class TemperatureReading(Base):
    __tablename__ = "temperature_readings"

    id = Column(Integer, primary_key=True, index=True)
    child_id = Column(
        Integer,
        ForeignKey("children.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sensor_id = Column(
        Integer,
        ForeignKey("sensors.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    value = Column(Float, nullable=False)  # °C
    # range_status: "hypothermia", "normal", "fever", etc.
    range_status = Column(String, nullable=True)
    # trend status: "rising slowly", "rapidly rising", ...
    status = Column(String, nullable=True)
    recorded_at = Column(DateTime(timezone=True), nullable=False)

    child = relationship("Child")
    sensor = relationship("Sensor")
