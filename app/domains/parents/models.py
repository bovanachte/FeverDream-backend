from sqlalchemy import String, Boolean, Column, Integer
from sqlalchemy.orm import relationship
from app.db.base_class import Base

class ParentProfile(Base):
    __tablename__ = "parents_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, unique=True, index=True)  # From Flutter userId
    user_email = Column(String, unique=True, index=True)  # For ref
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    preferred_language = Column(String, default="English")
    temperature_unit = Column(String, default="C")
    summary_emails = Column(Boolean, default=True)
    push_notifications = Column(Boolean, default=True)
    email_notifications = Column(Boolean, default=True)
    quiet_hours = Column(String, default="22:00 - 07:00")
    about_me = Column(String, nullable=True)

    # Many-to-many children
    children = relationship(
        "Child",
        secondary="child_parent_links",
        back_populates="parents",
    )
    settings = relationship(
        "ParentSettings",
        back_populates="parent",
        uselist=False,
        cascade="all, delete-orphan"
    )
