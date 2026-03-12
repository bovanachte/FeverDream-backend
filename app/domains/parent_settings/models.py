from sqlalchemy import String, Boolean, Column, Integer, ForeignKey, Float
from sqlalchemy.orm import relationship
from app.db.base_class import Base


class ParentSettings(Base):
    __tablename__ = "parent_settings"

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(
        Integer,
        ForeignKey("parents_profiles.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    # Profile preferences
    preferred_language = Column(String, default="English")
    temperature_unit = Column(String, default="C")

    # Notification settings
    push_notifications = Column(Boolean, default=True)
    quiet_hours = Column(String, default="22:00 - 07:00")

    # Alert thresholds (in Celsius)
    attention_temp = Column(Float, default=37.5)
    fever_temp = Column(Float, default=38.0)
    high_fever_temp = Column(Float, default=38.5)
    low_temp = Column(Float, default=35.0)

    # Alert toggles
    rapid_rise_alert = Column(Boolean, default=True)
    rapid_drop_alert = Column(Boolean, default=False)

    # Notification alert settings
    repeat_alerts = Column(String, default="Never")

    parent = relationship("ParentProfile", back_populates="settings")