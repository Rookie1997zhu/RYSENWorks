from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from apps.hs_codes.models import HsCode
from apps.hs_vectors.services import (
    RecommendDisabled,
    collect_candidates,
    hit_stats,
    parse_recommendation,
    parse_rewrite,
    recommend_codes,
)


class ParseTests(SimpleTestCase):
    def test_rewrite_extracts_json_from_prose(self):
        raw = '说明文字\n```json\n{"ko":["말"],"en":["horse"],"chapters":["0101"]}\n```'
        parsed = parse_rewrite(raw)
        self.assertEqual(parsed["ko"], ["말"])
        self.assertEqual(parsed["en"], ["horse"])
        parsed = parse_rewrite('{"ko":["컵","잔"],"en":["cup"],"chapters":["9617","12ab","96170"]}')
        self.assertEqual(parsed["ko"], ["컵", "잔"])
        self.assertEqual(parsed["chapters"], ["9617"])

    def test_recommendation_drops_unknown_codes(self):
        raw = '{"items":[{"hs_code":"9999999999","reason":"no"},{"hs_code":"0101211000","reason":""},{"hs_code":"0101211000","reason":"농가 사육용","missing_info":["材质"]}]}'
        chosen = parse_recommendation(raw, {"0101211000"})
        self.assertEqual(len(chosen), 1)
        self.assertEqual(chosen[0]["hs_code"], "0101211000")

    def test_hit_stats(self):
        stats = hit_stats([{"expected": "0101211000", "ranked": ["0101219000", "0101211000"]}])
        self.assertEqual(stats["top3_code"], 1)
        self.assertEqual(stats["top3_prefix"], 1)


class AiSearchTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.client = APIClient()
        self.admin = User.objects.create_user(username="ai_admin", password="pass", role="admin")
        self.staff = User.objects.create_user(username="ai_staff", password="pass", role="purchase")
        from apps.catalog.models import Customer

        customer = Customer.objects.create(name="AI客户")
        self.customer = User.objects.create_user(
            username="ai_customer", password="pass", role="customer", customer=customer
        )
        HsCode.objects.create(hs_code="0101211000", name_ko_official="농가 사육용", name_en_official="For farm breeding")
        cache.clear()

    def test_rewrite_failure_falls_back(self):
        def boom(_text):
            raise RuntimeError("down")

        found = collect_candidates("0101211000", rewriter=boom)
        self.assertEqual(found["mode"], "fallback")
        self.assertIn("0101211000", found["codes"])

    def test_snapshot_mismatch_skips_vector(self):
        from unittest.mock import patch

        with patch(
            "apps.hs_vectors.services.vector_status",
            return_value={"ready": False, "reason": "snapshot_mismatch"},
        ):
            found = collect_candidates(
                "farm",
                rewriter=lambda _text: {"ko": [], "en": ["farm breeding"], "chapters": ["0199"]},
            )
        self.assertEqual(found["vector_reason"], "snapshot_mismatch")
        self.assertEqual(found["mode"], "ai")

    def test_rate_limit_falls_back(self):
        from unittest.mock import patch

        with patch("apps.hs_vectors.services._rate_limited", return_value=True):
            found = collect_candidates("0101211000", user_id=self.admin.id)
        self.assertEqual(found["fallback_reason"], "rate_limited")

    def test_customer_forbidden(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/hs/ai-search/", {"q": "cup"}).status_code, 403)
        self.assertEqual(self.client.post("/api/hs/recommendations/", {"description": "杯"}, format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/hs/imports/", {}).status_code, 403)

    def test_staff_cannot_upload(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.post("/api/hs/imports/", {}).status_code, 403)

    def test_recommend_disabled(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/hs/recommendations/", {"description": "杯"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "HS_AI_RECOMMEND_DISABLED")

    @override_settings(HS_AI_RECOMMEND_ENABLED=True)
    def test_recommend_keeps_only_candidates(self):
        def picker(details):
            return parse_recommendation(
                '{"items":[{"hs_code":"0000000000","reason":"假的"},{"hs_code":"0101211000","reason":"농가 사육용","missing_info":["材质"]}]}',
                {item["hs_code"] for item in details},
            )

        result = recommend_codes(
            "farm breeding",
            picker=picker,
            rewriter=lambda _text: {"ko": [], "en": ["For farm breeding"], "chapters": []},
        )
        self.assertEqual([item["hs_code"] for item in result["items"]], ["0101211000"])
        self.assertNotIn("rate_raw", result["items"][0])

    def test_recommend_disabled_helper(self):
        with self.assertRaises(RecommendDisabled):
            recommend_codes("杯")
