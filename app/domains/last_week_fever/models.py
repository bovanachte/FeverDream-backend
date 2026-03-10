from sqlalchemy import Integer, Column, ForeignKey, JSON, String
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

    fever_days = Column(JSON, nullable=True)

    last_updated = Column(String, nullable=True)  # ISO timestamp string

    child = relationship("Child")