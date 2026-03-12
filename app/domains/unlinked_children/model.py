from sqlalchemy import Integer, Column, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.db.base_class import Base
from datetime import datetime, timezone


class UnlinkedChild(Base):
    __tablename__ = "unlinked_children"

    id = Column(Integer, primary_key=True, index=True)
    child_id = Column(
        Integer,
        ForeignKey("children.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    unlinked_at = Column(DateTime(timezone=True), nullable=False)
    deletion_scheduled_at = Column(DateTime(timezone=True), nullable=False)

    child = relationship("Child")

    @property
    def days_until_deletion(self) -> int:
        now = datetime.now(timezone.utc)
        remaining = self.deletion_scheduled_at - now
        return max(0, remaining.days)

    @property
    def is_ready_for_deletion(self) -> bool:
        return datetime.now(timezone.utc) >= self.deletion_scheduled_at