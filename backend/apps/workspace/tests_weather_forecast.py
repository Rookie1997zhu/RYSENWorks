from datetime import date
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from apps.workspace.weather import fetchDongguanWeather


class WeatherForecastTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_includes_today_range_humidity_and_next_two_days(self):
        resp = mock.Mock()
        resp.raise_for_status = mock.Mock()
        resp.json.return_value = {
            "current": {"temperature_2m": 25.1, "weather_code": 3, "relative_humidity_2m": 72},
            "daily": {
                "time": ["2026-12-08", "2026-12-09", "2026-12-10"],
                "weather_code": [3, 61, 0],
                "temperature_2m_max": [26.0, 22.4, 27.0],
                "temperature_2m_min": [18.0, 17.0, 19.0],
            },
        }
        client = mock.MagicMock()
        client.__enter__.return_value = client
        client.get.return_value = resp
        with mock.patch("apps.workspace.weather.httpx.Client", return_value=client):
            data = fetchDongguanWeather(today=date(2026, 12, 8))
        self.assertEqual(data["temperature_c"], 25.1)
        self.assertEqual(data["humidity_pct"], 72)
        self.assertEqual(data["temp_min_c"], 18.0)
        self.assertEqual(data["temp_max_c"], 26.0)
        self.assertEqual(
            data["forecast"],
            [
                {"date": "2026-12-09", "weather_code": 61, "weather_label": "小雨", "temperature_max_c": 22.4},
                {"date": "2026-12-10", "weather_code": 0, "weather_label": "晴", "temperature_max_c": 27.0},
            ],
        )

    def test_missing_daily_data_still_returns_current_weather(self):
        resp = mock.Mock()
        resp.raise_for_status = mock.Mock()
        resp.json.return_value = {"current": {"temperature_2m": 20, "weather_code": 1}}
        client = mock.MagicMock()
        client.__enter__.return_value = client
        client.get.return_value = resp
        with mock.patch("apps.workspace.weather.httpx.Client", return_value=client):
            data = fetchDongguanWeather(today=date(2026, 12, 8))
        self.assertTrue(data["available"])
        self.assertEqual(data["forecast"], [])
        self.assertIsNone(data["temp_max_c"])
