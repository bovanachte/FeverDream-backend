# app/domains/children/models.py
from sqlalchemy import String, Integer, Date, Column, ForeignKey
from sqlalchemy.orm import relationship
from app.db.base_class import Base

class Child(Base):
    __tablename__ = "children"

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(Integer, ForeignKey("parents_profiles.id", ondelete="CASCADE"), nullable=False)

    name = Column(String, nullable=False)
    date_of_birth = Column(Date, nullable=False)
    medical_history = Column(String, nullable=True)  # comma-separated tags or JSON later
    code = Column(String, unique=True, index=True)   # for "Add existing child"

    parent = relationship("ParentProfile", back_populates="children")
    sensors = relationship("Sensor", back_populates="child", cascade="all, delete-orphan")
    events = relationship("Event", back_populates="child", cascade="all, delete-orphan")

