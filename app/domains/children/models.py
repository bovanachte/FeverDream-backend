from sqlalchemy import String, Integer, Date, Column, ForeignKey, Table
from sqlalchemy.orm import relationship
from app.db.base_class import Base

# Association table for many-to-many
child_parent_association = Table(
    "child_parent_links",
    Base.metadata,
    Column(
        "child_id",
        Integer,
        ForeignKey("children.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "parent_id",
        Integer,
        ForeignKey("parents_profiles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

class Child(Base):
    __tablename__ = "children"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    date_of_birth = Column(Date, nullable=False)
    medical_history = Column(String, nullable=True)
    code = Column(String, unique=True, index=True)

    # many-to-many to parents
    parents = relationship(
        "ParentProfile",
        secondary=child_parent_association,
        back_populates="children",
    )

    # keep these so Event/Sensor mappers work
    sensors = relationship(
        "Sensor",
        back_populates="child",
        cascade="all, delete-orphan",
    )

    events = relationship(
        "Event",
        back_populates="child",
        cascade="all, delete-orphan",
    )
