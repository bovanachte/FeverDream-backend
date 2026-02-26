# tests/test_trend_logic.py

import unittest
from datetime import datetime, timedelta

from app.domains.temperature.service import classify_trend


class DummyReading:
    def __init__(self, value, at):
        self.value = value
        self.recorded_at = at


class TestTrendLogic(unittest.TestCase):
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
        # 38 -> 36 -> 38 over 40 minutes
        t0 = datetime(2026, 2, 26, 10, 0, 0)
        readings = [
            DummyReading(38.0, t0),
            DummyReading(36.0, t0 + timedelta(minutes=30)),
            DummyReading(38.0, t0 + timedelta(minutes=40)),
        ]
        trend = classify_trend(readings)
        self.assertEqual(trend, "rapidly rising")

    def test_need_three_readings(self):
        t0 = datetime(2026, 2, 26, 10, 0, 0)
        readings = [
            DummyReading(37.0, t0),
            DummyReading(37.5, t0 + timedelta(minutes=10)),
        ]
        trend = classify_trend(readings)
        self.assertIsNone(trend)


    def test_slow_rise_over_50_readings(self):
        # 50 readings over 100 minutes, from 37.0 to 38.0 (≈0.6 °C/h)
        t0 = datetime(2026, 2, 26, 10, 0, 0)
        readings = []
        n = 50
        start_temp = 37.0
        end_temp = 38.0
        for i in range(n):
            # spread over 100 minutes
            at = t0 + timedelta(minutes=2 * i)
            value = start_temp + (end_temp - start_temp) * i / (n - 1)
            readings.append(DummyReading(value, at))

        trend = classify_trend(readings)
        self.assertEqual(trend, "rising slowly")

    def test_slow_rise_small_total_change(self):
        # 50 readings over 100 minutes, from 37.0 to 37.3 (≈0.18 °C/h) => stable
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

    def test_slow_rise_then_flat_last_leg(self):
        # 49 readings rising slowly, last one flat (no spike) -> still rising slowly
        t0 = datetime(2026, 2, 26, 14, 0, 0)
        readings = []
        n = 50
        start_temp = 37.0
        mid_temp = 37.8
        for i in range(n - 1):
            at = t0 + timedelta(minutes=2 * i)
            value = start_temp + (mid_temp - start_temp) * i / (n - 2)
            readings.append(DummyReading(value, at))

        # last point same as previous to avoid last-leg spike
        last_at = t0 + timedelta(minutes=2 * (n - 1))
        last_value = readings[-1].value
        readings.append(DummyReading(last_value, last_at))

        trend = classify_trend(readings)
        self.assertEqual(trend, "rising slowly")

if __name__ == "__main__":
    unittest.main()
