# tests/test_temperature_service.py

import unittest
from datetime import datetime, timedelta

from app.domains.temperature.service import (
    classify_range,
    classify_trend,
    process_new_reading,
)


class DummyReading:
    def __init__(self, value, at):
        self.value = value
        self.recorded_at = at


class DummySession:
    """
    Minimal AsyncSession stub for process_new_reading tests.
    It returns the readings we inject via `set_readings_for_child`.
    """

    def __init__(self):
        self._readings_by_child = {}

    def set_readings_for_child(self, child_id, readings):
        self._readings_by_child[child_id] = readings

    async def execute(self, stmt):
        # Ignore stmt; just return stored readings for the child in the WHERE.
        # We extract child_id from the last comparator in the WHERE clause.
        class Result:
            def __init__(self, readings):
                self._readings = readings

            def scalars(self):
                return iter(self._readings)

        # Very small hack: assume we only test with one child_id at a time.
        # In tests we set only one key.
        if len(self._readings_by_child) == 1:
            readings = list(self._readings_by_child.values())[0]
        else:
            readings = []

        return Result(readings)


class TestClassifyRange(unittest.TestCase):
    def test_range_hypothermia(self):
        self.assertEqual(classify_range(35.5), "hypothermia")

    def test_range_low(self):
        self.assertEqual(classify_range(36.2), "low")

    def test_range_normal(self):
        self.assertEqual(classify_range(37.0), "normal")

    def test_range_fever(self):
        self.assertEqual(classify_range(38.2), "fever")

    def test_range_high_fever(self):
        self.assertEqual(classify_range(39.5), "high fever")


class TestClassifyTrend(unittest.TestCase):
    def test_need_three_readings(self):
        t0 = datetime(2026, 2, 26, 10, 0, 0)
        readings = [
            DummyReading(37.0, t0),
            DummyReading(37.5, t0 + timedelta(minutes=10)),
        ]
        trend = classify_trend(readings)
        self.assertIsNone(trend)

    def test_three_points_flat(self):
        t0 = datetime(2026, 2, 26, 10, 0, 0)
        readings = [
            DummyReading(37.0, t0),
            DummyReading(37.1, t0 + timedelta(minutes=20)),
            DummyReading(37.0, t0 + timedelta(minutes=40)),
        ]
        trend = classify_trend(readings)
        self.assertEqual(trend, "stable")

    def test_rapid_rise_last_leg(self):
        # 38 -> 36 -> 38 over 40 minutes, last leg must dominate
        t0 = datetime(2026, 2, 26, 10, 0, 0)
        readings = [
            DummyReading(38.0, t0),
            DummyReading(36.0, t0 + timedelta(minutes=30)),
            DummyReading(38.0, t0 + timedelta(minutes=40)),
        ]
        trend = classify_trend(readings)
        self.assertEqual(trend, "rapidly rising")

    def test_slow_rise_over_many_points(self):
        # 50 readings over 100 minutes, from 37.0 to 38.0 ≈ 0.6 °C/h -> rising slowly
        t0 = datetime(2026, 2, 26, 11, 0, 0)
        readings = []
        n = 50
        start_temp = 37.0
        end_temp = 38.0
        for i in range(n):
            at = t0 + timedelta(minutes=2 * i)
            value = start_temp + (end_temp - start_temp) * i / (n - 1)
            readings.append(DummyReading(value, at))

        trend = classify_trend(readings)
        self.assertEqual(trend, "rising slowly")

    def test_small_change_stays_stable(self):
        # 50 readings, 37.0 -> 37.3, less than 0.3 °C/h -> stable
        t0 = datetime(2026, 2, 26, 12, 0, 0)
        readings = []
        n = 50
        start_temp = 37.0
        end_temp = 37.3
        for i in range(n):
            at = t0 + timedelta(minutes=2 * i)
            value = start_temp + (end_temp - start_temp) * i / (n - 1)
            readings.append(DummyReading(value, at))

        trend = classify_trend(readings)
        self.assertEqual(trend, "stable")


class TestProcessNewReading(unittest.IsolatedAsyncioTestCase):
    async def test_no_alert_for_normal_stable_temp(self):
        db = DummySession()
        child_id = 1
        db.set_readings_for_child(child_id, [])  # no history

        should_alert, range_status, trend_status = await process_new_reading(
            db,
            child_id=child_id,
            sensor_id=None,
            value=37.0,
            window_minutes=60,
        )

        self.assertFalse(should_alert)
        self.assertEqual(range_status, "normal")
        self.assertIsNone(trend_status)

    async def test_alert_for_high_fever_even_without_trend(self):
        db = DummySession()
        child_id = 1
        db.set_readings_for_child(child_id, [])

        should_alert, range_status, trend_status = await process_new_reading(
            db,
            child_id=child_id,
            sensor_id=None,
            value=39.5,
            window_minutes=60,
        )

        self.assertTrue(should_alert)
        self.assertEqual(range_status, "high fever")
        self.assertIsNone(trend_status)


if __name__ == "__main__":
    unittest.main()
