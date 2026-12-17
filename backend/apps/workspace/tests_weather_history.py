from datetime import date, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order
from apps.workspace.models import WeatherDaily
from apps.workspace.weather_history import (
    collectWeatherHistory,
    fetchArchive,
    getDay,
    upsertDays,
)

User = get_user_model()
TODAY = date(2026, 12, 17)


def _row(day, code=3, tmax=22.1):
    return {
        "date": day,
        "weather_code": code,
        "temp_max_c": tmax,
        "temp_min_c": 14.8,
        "temp_mean_c": 18.1,
        "humidity_mean_pct": 74,
        "precipitation_mm": 0.0,
        "wind_max_kmh": 11.7,
        "wind_gust_max_kmh": 25.2,
    }


def _rows(start, end):
    return [_row(start + timedelta(days=i)) for i in range((end - start).days + 1)]


class FetchArchiveTests(TestCase):
    def _client(self, payload=None, error=None):
        resp = mock.Mock()
        resp.raise_for_status = mock.Mock()
        resp.json.return_value = payload
        client = mock.MagicMock()
        client.__enter__.return_value = client
        if error:
            client.get.side_effect = error
        else:
            client.get.return_value = resp
        return client

    def test_parses_daily_arrays_into_rows(self):
        payload = {
            "daily": {
                "time": ["2026-12-16", "2026-12-17"],
                "weather_code": [63, 53],
                "temperature_2m_max": [16.7, 18.7],
                "temperature_2m_min": [13.1, 12.9],
                "temperature_2m_mean": [15.2, 15.5],
                "relative_humidity_2m_mean": [88, 82],
                "precipitation_sum": [17.7, 2.5],
                "wind_speed_10m_max": [10.6, 9.9],
                "wind_gusts_10m_max": [30.1, 28.0],
            }
        }
        client = self._client(payload)
        with mock.patch("apps.workspace.weather_history.httpx.Client", return_value=client):
            rows = fetchArchive(date(2026, 12, 16), date(2026, 12, 17))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["date"], date(2026, 12, 16))
        self.assertEqual(rows[0]["weather_code"], 63)
        self.assertEqual(rows[0]["precipitation_mm"], 17.7)
        self.assertEqual(rows[1]["wind_gust_max_kmh"], 28.0)
        params = client.get.call_args.kwargs["params"]
        self.assertEqual((params["start_date"], params["end_date"]), ("2026-12-16", "2026-12-17"))

    def test_failure_returns_none(self):
        client = self._client(error=RuntimeError("down"))
        with mock.patch("apps.workspace.weather_history.httpx.Client", return_value=client):
            self.assertIsNone(fetchArchive(date(2026, 12, 16), date(2026, 12, 17)))


class UpsertTests(TestCase):
    def test_idempotent_and_updates_values(self):
        upsertDays([_row(date(2026, 12, 1), tmax=20.0)], today=TODAY)
        upsertDays([_row(date(2026, 12, 1), tmax=21.5)], today=TODAY)
        self.assertEqual(WeatherDaily.objects.count(), 1)
        self.assertEqual(WeatherDaily.objects.get().temp_max_c, 21.5)

    def test_recent_days_are_not_final_until_archive_settles(self):
        upsertDays([_row(date(2026, 12, 16)), _row(date(2026, 12, 1))], today=TODAY)
        self.assertFalse(WeatherDaily.objects.get(date=date(2026, 12, 16)).is_final)
        self.assertTrue(WeatherDaily.objects.get(date=date(2026, 12, 1)).is_final)


@mock.patch("apps.workspace.weather_history.fetchArchive")
class CollectTests(TestCase):
    def _order(self, start):
        customer, _ = Customer.objects.get_or_create(name="天气客户")
        admin, _ = User.objects.get_or_create(username="wh_admin", defaults={"role": "admin"})
        return Order.objects.create(
            order_no=f"WH-{start}",
            name="x",
            customer=customer,
            customer_seq=Order.objects.count() + 1,
            delivery_date=start,
            start_date=start,
            current_stage=Order.Stage.PURCHASE,
            created_by=admin,
        )

    def test_empty_table_starts_from_earliest_order_and_ends_yesterday(self, fetch):
        fetch.side_effect = lambda s, e: _rows(s, e)
        self._order(date(2026, 12, 1))
        self._order(date(2026, 12, 10))
        collectWeatherHistory(today=TODAY)
        fetch.assert_called_once_with(date(2026, 12, 1), date(2026, 12, 16))
        self.assertEqual(WeatherDaily.objects.count(), 16)

    def test_no_orders_starts_from_yesterday(self, fetch):
        fetch.side_effect = lambda s, e: _rows(s, e)
        collectWeatherHistory(today=TODAY)
        fetch.assert_called_once_with(date(2026, 12, 16), date(2026, 12, 16))

    def test_gap_fill_continues_after_last_settled_day(self, fetch):
        fetch.side_effect = lambda s, e: _rows(s, e)
        upsertDays(_rows(date(2026, 12, 1), date(2026, 12, 5)), today=TODAY)
        collectWeatherHistory(today=TODAY)
        fetch.assert_called_once_with(date(2026, 12, 6), date(2026, 12, 16))

    def test_unsettled_days_are_refetched(self, fetch):
        fetch.side_effect = lambda s, e: _rows(s, e)
        upsertDays(_rows(date(2026, 12, 1), date(2026, 12, 15)), today=TODAY)
        collectWeatherHistory(today=TODAY)
        # 12 月 11 日之后的数据还没定稿，从第一条没定稿的开始重取
        first_unsettled = WeatherDaily.objects.filter(is_final=False).order_by("date").first().date
        fetch.assert_called_once_with(first_unsettled, date(2026, 12, 16))

    def test_already_up_to_date_makes_no_request(self, fetch):
        upsertDays(_rows(date(2026, 12, 1), date(2026, 12, 5)), today=date(2026, 12, 30))
        collectWeatherHistory(today=date(2026, 12, 6))
        fetch.assert_not_called()

    def test_long_ranges_are_split_into_chunks_of_at_most_a_year(self, fetch):
        fetch.side_effect = lambda s, e: _rows(s, e)
        self._order(date(2024, 1, 1))
        collectWeatherHistory(today=TODAY)
        self.assertGreater(fetch.call_count, 1)
        for call in fetch.call_args_list:
            start, end = call.args
            self.assertLessEqual((end - start).days, 365)
        self.assertEqual(WeatherDaily.objects.count(), (date(2026, 12, 16) - date(2024, 1, 1)).days + 1)

    def test_fetch_failure_writes_nothing_and_does_not_raise(self, fetch):
        fetch.return_value = None
        self._order(date(2026, 12, 1))
        result = collectWeatherHistory(today=TODAY)
        self.assertEqual(WeatherDaily.objects.count(), 0)
        self.assertIn("失败", result)


@mock.patch("apps.workspace.weather_history.fetchArchive")
class GetDayTests(TestCase):
    def test_reads_from_table(self, fetch):
        upsertDays([_row(date(2026, 12, 1), code=63)], today=TODAY)
        day = getDay(date(2026, 12, 1))
        self.assertEqual(day["weather_code"], 63)
        fetch.assert_not_called()

    def test_missing_past_day_is_fetched_once_and_stored(self, fetch):
        fetch.return_value = [_row(date(2026, 11, 1), code=0)]
        self.assertEqual(getDay(date(2026, 11, 1), today=TODAY)["weather_code"], 0)
        getDay(date(2026, 11, 1), today=TODAY)
        fetch.assert_called_once_with(date(2026, 11, 1), date(2026, 11, 1))
        self.assertEqual(WeatherDaily.objects.count(), 1)

    def test_today_is_fetched_fresh_and_never_stored(self, fetch):
        fetch.return_value = [_row(TODAY, code=1)]
        self.assertEqual(getDay(TODAY, today=TODAY)["weather_code"], 1)
        self.assertEqual(WeatherDaily.objects.count(), 0)

    def test_unavailable_returns_none(self, fetch):
        fetch.return_value = None
        self.assertIsNone(getDay(date(2026, 11, 1), today=TODAY))


class HistoryEndpointTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username="wh_staff", password="x", role="purchase")
        self.customer = User.objects.create_user(username="wh_cust", password="x", role="customer")
        self.api = APIClient()
        self.api.force_authenticate(self.staff)
        upsertDays(_rows(date(2026, 11, 1), date(2026, 11, 5)), today=TODAY)

    def test_customer_is_forbidden(self):
        self.api.force_authenticate(self.customer)
        self.assertEqual(self.api.get("/api/workspace/weather/history/?date=2026-11-01").status_code, 403)

    def test_single_day(self):
        res = self.api.get("/api/workspace/weather/history/?date=2026-11-02")
        self.assertEqual(res.status_code, 200)
        data = res.data["data"]
        self.assertTrue(data["available"])
        self.assertEqual(data["day"]["date"], "2026-11-02")
        self.assertEqual(data["day"]["weather_label"], "阴")
        self.assertEqual(data["first_date"], "2026-11-01")

    def test_unknown_day_in_past_without_data_is_unavailable(self):
        with mock.patch("apps.workspace.weather_history.fetchArchive", return_value=None):
            res = self.api.get("/api/workspace/weather/history/?date=2026-10-01")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["data"]["available"])

    def test_future_date_and_bad_format_are_rejected(self):
        self.assertEqual(self.api.get("/api/workspace/weather/history/?date=2999-01-01").status_code, 400)
        self.assertEqual(self.api.get("/api/workspace/weather/history/?date=abc").status_code, 400)
        self.assertEqual(self.api.get("/api/workspace/weather/history/").status_code, 400)

    def test_range_lists_days_and_caps_length(self):
        res = self.api.get("/api/workspace/weather/history/?from=2026-11-01&to=2026-11-03")
        self.assertEqual([d["date"] for d in res.data["data"]["days"]], ["2026-11-01", "2026-11-02", "2026-11-03"])
        too_long = self.api.get("/api/workspace/weather/history/?from=2024-01-01&to=2026-11-03")
        self.assertEqual(too_long.status_code, 400)


class DailySchedulerTests(TestCase):
    def test_weather_collection_is_a_daily_job(self):
        from apps.notifications.management.commands import run_daily_scheduler

        with mock.patch.object(
            run_daily_scheduler, "collectWeatherHistory", return_value="已是最新"
        ) as job:
            results = run_daily_scheduler.runDailyJobs()
        job.assert_called_once()
        self.assertEqual(results["weather_history"], "ok")

    def test_weather_failure_does_not_block_other_jobs(self):
        from apps.notifications.management.commands import run_daily_scheduler

        with mock.patch.object(
            run_daily_scheduler, "collectWeatherHistory", side_effect=RuntimeError("boom")
        ):
            results = run_daily_scheduler.runDailyJobs()
        self.assertEqual(results["weather_history"], "failed")
        self.assertEqual(results["analytics_rollup"], "ok")
