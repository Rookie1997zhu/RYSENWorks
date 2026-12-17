from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.workspace.exchange import CACHE_KEY, fetchCnyKrw

User = get_user_model()

TODAY = date(2026, 12, 17)
TS_TODAY = 1797497406  # 2026-12-17 UTC


def _response(usd_cny, usd_krw, timestamp=TS_TODAY, success=True):
    resp = mock.Mock()
    resp.raise_for_status = mock.Mock()
    if success:
        resp.json.return_value = {
            "success": True,
            "timestamp": timestamp,
            "source": "USD",
            "quotes": {"USDCNY": usd_cny, "USDKRW": usd_krw},
        }
    else:
        resp.json.return_value = {"success": False, "error": {"code": 101, "info": "invalid key"}}
    return resp


def _client(*responses):
    client = mock.MagicMock()
    client.__enter__.return_value = client
    client.get.side_effect = list(responses)
    return client


def _patch(client):
    return mock.patch("apps.workspace.exchange.httpx.Client", return_value=client)


@override_settings(EXCHANGE_API_KEY="test-key")
class ExchangeRateTests(TestCase):
    def setUp(self):
        cache.clear()
        patcher = mock.patch("apps.workspace.exchange.time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        cache.clear()

    def _good_client(self):
        # 今天 1345.58 / 6.71175 ≈ 200.47；昨天 1354.13 / 6.71175 ≈ 201.75
        return _client(_response(6.71175, 1345.5803), _response(6.71175, 1354.130134))

    def test_rate_change_and_reverse_value(self):
        with _patch(self._good_client()):
            data = fetchCnyKrw(today=TODAY)
        self.assertTrue(data["available"])
        self.assertFalse(data["stale"])
        self.assertEqual(data["cny_to_krw"], 200.48)
        self.assertEqual(data["change"], -1.27)
        self.assertEqual(data["krw1000_to_cny"], 4.99)
        self.assertEqual(data["rate_date"], "2026-12-17")

    def test_key_is_sent_and_only_two_calls_are_made(self):
        client = self._good_client()
        with _patch(client):
            fetchCnyKrw(today=TODAY)
        self.assertEqual(client.get.call_count, 2)
        for call in client.get.call_args_list:
            self.assertEqual(call.kwargs["params"]["access_key"], "test-key")
        self.assertEqual(client.get.call_args_list[1].kwargs["params"]["date"], "2026-12-16")

    def test_waits_between_the_two_calls_to_stay_under_the_burst_limit(self):
        with _patch(self._good_client()):
            fetchCnyKrw(today=TODAY)
        self.sleep.assert_called_once()
        self.assertGreaterEqual(self.sleep.call_args.args[0], 1.0)

    def test_refreshes_once_per_day(self):
        client = self._good_client()
        with _patch(client):
            fetchCnyKrw(today=TODAY)
            fetchCnyKrw(today=TODAY)
        self.assertEqual(client.get.call_count, 2)
        next_day = _client(_response(6.7, 1340.0), _response(6.71175, 1345.5803))
        with _patch(next_day):
            data = fetchCnyKrw(today=date(2026, 12, 18))
        self.assertEqual(next_day.get.call_count, 2)
        self.assertEqual(data["cny_to_krw"], 200.0)

    @override_settings(EXCHANGE_API_KEY="")
    def test_without_key_it_is_unavailable_and_makes_no_request(self):
        with mock.patch("apps.workspace.exchange.httpx.Client") as client:
            data = fetchCnyKrw(today=TODAY)
        self.assertFalse(data["available"])
        client.assert_not_called()

    def test_api_error_falls_back_to_last_good_value(self):
        with _patch(self._good_client()):
            fetchCnyKrw(today=TODAY)
        with _patch(_client(_response(0, 0, success=False))):
            data = fetchCnyKrw(today=date(2026, 12, 18))
        self.assertTrue(data["available"])
        self.assertTrue(data["stale"])
        self.assertEqual(data["cny_to_krw"], 200.48)

    def test_failure_without_history_is_unavailable_and_not_retried_at_once(self):
        failing = _client(_response(0, 0, success=False))
        with _patch(failing):
            first = fetchCnyKrw(today=TODAY)
            second = fetchCnyKrw(today=TODAY)
        self.assertFalse(first["available"])
        self.assertFalse(second["available"])
        self.assertEqual(failing.get.call_count, 1)

    def test_network_error_is_handled(self):
        with mock.patch("apps.workspace.exchange.httpx.Client", side_effect=RuntimeError("down")):
            data = fetchCnyKrw(today=TODAY)
        self.assertFalse(data["available"])

    def test_endpoint_permissions(self):
        staff = User.objects.create_user(username="fx_staff", password="x", role="purchase")
        customer = User.objects.create_user(username="fx_cust", password="x", role="customer")
        api = APIClient()
        api.force_authenticate(customer)
        self.assertEqual(api.get("/api/workspace/exchange-rate/").status_code, 403)
        api.force_authenticate(staff)
        with mock.patch("apps.workspace.views.fetchCnyKrw", return_value={"available": False}):
            res = api.get("/api/workspace/exchange-rate/")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["data"]["available"])
