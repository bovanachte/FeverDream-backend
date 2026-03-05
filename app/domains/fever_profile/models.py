from sqlalchemy import Integer, Column, ForeignKey, String, Float, JSON
from sqlalchemy.orm import relationship
from app.db.base_class import Base


class FeverProfile(Base):
    __tablename__ = "fever_profiles"

    id = Column(Integer, primary_key=True, index=True)
    child_id = Column(
        Integer,
        ForeignKey("children.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    peak_fever_start_hour = Column(Integer, nullable=True)  # 0-23
    peak_fever_end_hour = Column(Integer, nullable=True)    # 0-23
    peak_fever_frequency = Column(Float, nullable=True)     # percentage

    hourly_fever_distribution = Column(JSON, nullable=True)

    # Format: {
    #   "medication_name": {
    #     "avg_time_to_drop_minutes": 20,
    #     "avg_temp_drop_celsius": 0.8,
    #     "effectiveness_rate": 0.85,
    #     "sample_count": 15
    #   }
    # }
    medication_effectiveness = Column(JSON, nullable=True)

    total_fever_episodes = Column(Integer, default=0)
    avg_fever_duration_minutes = Column(Float, nullable=True)
    highest_recorded_temp = Column(Float, nullable=True)
    
    last_analyzed = Column(String, nullable=True)
    analysis_period_days = Column(Integer, default=30)

    child = relationship("Child")
