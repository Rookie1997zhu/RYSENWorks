from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.analytics.models import BehaviorDailyStat, BehaviorEvent
from apps.analytics.services import (
    normalizeApiPath,
    purgeEventsOlderThan,
    rankingForRange,
    rollupDay,
)

User = get_user_model()
EventType = BehaviorEvent.EventType


class NormalizeApiPathTests(TestCase):
    def test_numeric_segments_and_query_removed(self):
        self.assertEqual(normalizeApiPath("/api/orders/12/stages/3/?x=1"), "/api/orders/:id/stages/:id/")
        self.assertEqual(normalizeApiPath("/api/orders/12"), "/api/orders/:id")


class IngestTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.staff = User.objects.create_user(username="staff", password="x", role="purchase")
        self.customer = User.objects.create_user(username="cust", password="x", role="customer")

    def _post(self, events, **extra):
        return self.client.post(
            "/api/analytics/events/",
            {"session_key": "s1", "events": events, **extra},
            format="json",
        )

    def test_staff_batch_saved_with_server_identity(self):
        self.client.force_authenticate(self.staff)
        res = self._post(
            [
                {"type": "pageview", "route": "/orders"},
                {"type": "search", "route": "/orders", "target": "  Steel   PLATE "},
            ]
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["data"]["accepted"], 2)
        search = BehaviorEvent.objects.get(event_type=EventType.SEARCH)
        self.assertEqual(search.target, "steel plate")
        self.assertEqual(search.user, self.staff)
        self.assertEqual(search.role, "purchase")

    def test_customer_forbidden(self):
        self.client.force_authenticate(self.customer)
        res = self._post([{"type": "pageview", "route": "/orders"}])
        self.assertEqual(res.status_code, 403)
        self.assertEqual(BehaviorEvent.objects.count(), 0)

    def test_server_event_type_rejected(self):
        self.client.force_authenticate(self.staff)
        res = self._post([{"type": "server_error", "route": "/x"}])
        self.assertEqual(res.status_code, 400)

    def test_batch_size_limited(self):
        self.client.force_authenticate(self.staff)
        res = self._post([{"type": "pageview", "route": "/a"}] * 51)
        self.assertEqual(res.status_code, 400)

    def test_oversized_meta_rejected(self):
        self.client.force_authenticate(self.staff)
        res = self._post([{"type": "action", "target": "x", "meta": {"blob": "a" * 3000}}])
        self.assertEqual(res.status_code, 400)

    def test_android_client_accepted_and_not_mixed_as_miniapp(self):
        self.client.force_authenticate(self.staff)
        res = self._post(
            [{"type": "pageview", "route": "/pages/orders/index"}],
            client="android",
        )
        self.assertEqual(res.status_code, 201)
        event = BehaviorEvent.objects.get()
        self.assertEqual(event.client, BehaviorEvent.Client.ANDROID)
        self.assertNotEqual(event.client, BehaviorEvent.Client.MINIAPP)

    def test_unknown_client_rejected(self):
        self.client.force_authenticate(self.staff)
        res = self._post([{"type": "pageview", "route": "/orders"}], client="ios")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(BehaviorEvent.objects.count(), 0)


class RollupTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", password="x", role="purchase")
        self.day = timezone.localdate() - timedelta(days=1)
        created = timezone.now() - timedelta(days=1)
        rows = [
            (EventType.PAGEVIEW, "/orders", "", None, None),
            (EventType.PAGEVIEW, "/orders", "", None, None),
            (EventType.PAGE_STAY, "/orders", "", 4000, None),
            (EventType.ACTION, "/orders", "order_advance", None, None),
            (EventType.API, "/orders", "POST /api/orders/:id/advance/", 300, 400),
            (EventType.SERVER_SLOW, "/api/orders/", "GET /api/orders/", 1500, 200),
            (EventType.RAGE_CLICK, "/orders/:id", "button:" + "x" * 300, None, None),
            (EventType.RAGE_CLICK, "/orders/:id", "button:" + "x" * 301, None, None),
        ]
        for event_type, route, target, duration, status in rows:
            BehaviorEvent.objects.create(
                user=self.user,
                role="purchase",
                session_key="s1",
                event_type=event_type,
                route=route,
                target=target[:255],
                duration_ms=duration,
                status_code=status,
                created_at=created,
            )

    def test_rollup_is_idempotent(self):
        first = rollupDay(self.day)
        second = rollupDay(self.day)
        self.assertEqual(first, second)
        self.assertEqual(BehaviorDailyStat.objects.filter(date=self.day).count(), first)

    def test_page_and_api_stats(self):
        rollupDay(self.day)
        page = BehaviorDailyStat.objects.get(date=self.day, dimension="page", key="/orders")
        self.assertEqual(page.count, 2)
        self.assertEqual(page.duration_sum, 4000)
        api = BehaviorDailyStat.objects.get(
            date=self.day, dimension="api", key="POST /api/orders/:id/advance/"
        )
        self.assertEqual(api.error_count, 1)

    def test_ranking_reads_stored_stats(self):
        rollupDay(self.day)
        items = rankingForRange(7, "api", "avg_duration_ms", 10)
        self.assertEqual(items[0]["key"], "GET /api/orders/")
        self.assertEqual(items[0]["avg_duration_ms"], 1500)

    def test_purge_old_events(self):
        old = BehaviorEvent.objects.create(event_type=EventType.PAGEVIEW, route="/old")
        BehaviorEvent.objects.filter(id=old.id).update(created_at=timezone.now() - timedelta(days=200))
        deleted = purgeEventsOlderThan(180)
        self.assertEqual(deleted, 1)
        self.assertFalse(BehaviorEvent.objects.filter(id=old.id).exists())


class ConsoleAnalyticsApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="x", role="admin")
        self.staff = User.objects.create_user(username="staff", password="x", role="purchase")
        BehaviorEvent.objects.create(user=self.staff, event_type=EventType.PAGEVIEW, route="/orders")

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/console/analytics/overview/").status_code, 403)

    def test_overview_contains_today(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/console/analytics/overview/", {"days": 7})
        self.assertEqual(res.status_code, 200)
        data = res.data["data"]
        self.assertEqual(data["today"]["pageviews"], 1)
        self.assertEqual(len(data["trend"]), 7)

    def test_user_ranking_has_label(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/console/analytics/rankings/", {"dimension": "user"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["data"]["items"][0]["label"], "staff")

    def test_event_list_paginated(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/console/analytics/events/", {"event_type": "pageview"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["data"]["pagination"]["count"], 1)


class DailyJobsTests(TestCase):
    def test_failed_job_does_not_block_others(self):
        from unittest import mock

        from apps.common.scheduler_state import schedulerStatus
        from apps.notifications.management.commands import run_daily_scheduler

        cache.clear()
        with mock.patch.object(
            run_daily_scheduler, "sendDateReminders", side_effect=RuntimeError("boom")
        ), mock.patch.object(run_daily_scheduler, "collectWeatherHistory", return_value="skip"):
            results = run_daily_scheduler.runDailyJobs()
        self.assertEqual(results["date_reminders"], "failed")
        self.assertEqual(results["analytics_rollup"], "ok")
        self.assertEqual(results["analytics_purge"], "ok")
        last_runs = schedulerStatus()["last_runs"]
        self.assertFalse(last_runs["date_reminders"]["ok"])
        self.assertIn("boom", last_runs["date_reminders"]["detail"])


@override_settings(ANALYTICS_SLOW_REQUEST_MS=0)
class ServerMonitorMiddlewareTests(TestCase):
    def test_slow_request_recorded(self):
        user = User.objects.create_user(username="admin", password="x", role="admin")
        client = APIClient()
        client.force_authenticate(user)
        client.get("/api/users/")
        event = BehaviorEvent.objects.get(event_type=EventType.SERVER_SLOW)
        self.assertEqual(event.target, "GET /api/users/")
        self.assertEqual(event.client, "server")

    def test_excluded_paths_not_recorded(self):
        APIClient().get("/api/health/")
        self.assertFalse(BehaviorEvent.objects.exists())
