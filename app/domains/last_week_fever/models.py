from sqlalchemy import Integer, Column, ForeignKey, Float, String
from sqlalchemy.orm import relationship
from app.db.base_class import Base


class LastWeekFever(Base):
    __tablename__ = "last_week_fever"

    id = Column(Integer, primary_key=True, index=True)
    child_id = Column(
        Integer,
        ForeignKey("children.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    fever_day_count = Column(Integer, default=0)
    max_temp = Column(Float, nullable=True)            
    min_temp = Column(Float, nullable=True)
    seizure_count = Column(Integer, default=0)
    medication_count = Column(Integer, default=0)

    last_updated = Column(String, nullable=True)

    child = relationship("Child")