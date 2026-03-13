import pytest
from datetime import datetime, timezone

from domains.fever_profile.schemas import (
    HourlyDistribution,
    MedicationEffectiveness,
    FeverProfileBase,
    FeverProfileResponse,
    FeverProfileAnalysisRequest,
    MedicationImpactAnalysis,
)


@pytest.mark.solitary
def test_hourly_distribution_happy_path():
    hd = HourlyDistribution(hour=12, frequency=0.25)

    assert hd.hour == 12
    assert hd.frequency == 0.25


@pytest.mark.solitary
def test_hourly_distribution_invalid_hour_rejected():
    with pytest.raises(Exception):
        HourlyDistribution(hour=24, frequency=0.1)  # 0–23 verwacht


@pytest.mark.solitary
def test_medication_effectiveness_defaults_and_types():
    me = MedicationEffectiveness(medication_name="Paracetamol")

    assert me.medication_name == "Paracetamol"
    assert me.avg_time_to_drop_minutes is None
    assert me.avg_temp_drop_celsius is None
    assert me.effectiveness_rate is None
    assert me.sample_count == 0


@pytest.mark.solitary
def test_medication_effectiveness_full_values():
    me = MedicationEffectiveness(
        medication_name="Ibuprofen",
        avg_time_to_drop_minutes=20.5,
        avg_temp_drop_celsius=1.2,
        effectiveness_rate=0.85,
        sample_count=10,
    )

    assert me.medication_name == "Ibuprofen"
    assert me.avg_time_to_drop_minutes == 20.5
    assert me.avg_temp_drop_celsius == 1.2
    assert me.effectiveness_rate == 0.85
    assert me.sample_count == 10


@pytest.mark.solitary
def test_fever_profile_base_defaults():
    fp = FeverProfileBase(child_id=1)

    assert fp.child_id == 1
    assert fp.peak_fever_start_hour is None
    assert fp.peak_fever_end_hour is None
    assert fp.peak_fever_frequency is None
    assert fp.hourly_fever_distribution is None
    assert fp.medication_effectiveness is None
    assert fp.total_fever_episodes == 0
    assert fp.avg_fever_duration_minutes is None

