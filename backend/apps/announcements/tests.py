from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.catalog.models import Customer
from apps.console.storage_scan import referencedObjectNames

from .models import Announcement, AnnouncementAttachment, AnnouncementRead

User = get_user_model()
BASE = "/api/announcements/"


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class AnnouncementTestCase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="an_admin", password="x", role="admin")
        self.staff = {
            role: User.objects.create_user(username=f"an_{role}", password="x", role=role)
            for role in ("purchase", "warehouse", "production")
        }
        self.buyer = User.objects.create_user(
            username="an_buyer", password="x", role="customer", customer=Customer.objects.create(name="AnCo")
        )
        self.bot = User.objects.create_user(username="an_bot", password="x", role="bot")
        self.client = APIClient()
        self.today = timezone.localdate()

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def make(self, title="停机维护", **kw):
        kw.setdefault("body_html", "<p>正文</p>")
        kw.setdefault("starts_on", self.today)
        return Announcement.objects.create(title=title, created_by=self.admin, **kw)

    def titles(self, path, user=None):
        res = self.as_(user or self.staff["purchase"]).get(BASE + path)
        self.assertEqual(res.status_code, 200, res.data)
        return [row["title"] for row in res.data["data"]["items"]]


class VisibilityTests(AnnouncementTestCase):
    def test_only_internal_staff(self):
        item = self.make()
        paths = ("", "popup/", "unread-count/", f"{item.id}/")
        for user in (self.admin, *self.staff.values()):
            for path in paths:
                self.assertEqual(self.as_(user).get(BASE + path).status_code, 200, (user.username, path))
        for user in (self.buyer, self.bot):
            for path in paths:
                self.assertEqual(self.as_(user).get(BASE + path).status_code, 403, (user.username, path))
            for path in ("hide/", f"{item.id}/read/", f"{item.id}/translate/"):
                self.assertEqual(self.as_(user).post(BASE + path, {}, format="json").status_code, 403, path)

    def test_list_hides_future_and_keeps_expired(self):
        self.make("current")
        self.make("expired", starts_on=self.today - timedelta(days=9), ends_on=self.today - timedelta(days=1))
        future = self.make("future", starts_on=self.today + timedelta(days=1))
        self.assertEqual(self.titles(""), ["current", "expired"])
        self.assertEqual(self.as_(self.staff["purchase"]).get(f"{BASE}{future.id}/").status_code, 404)

    def test_popup_only_active_popup_ones_newest_first(self):
        self.make("old", starts_on=self.today - timedelta(days=3))
        self.make("new")
        self.make("last-day", starts_on=self.today - timedelta(days=5), ends_on=self.today)
        self.make("silent", popup=False)
        self.make("expired", starts_on=self.today - timedelta(days=9), ends_on=self.today - timedelta(days=1))
        self.make("future", starts_on=self.today + timedelta(days=1))
        self.assertEqual(self.titles("popup/"), ["new", "old", "last-day"])

    def test_hide_for_seven_days_is_per_user(self):
        item = self.make()
        res = self.as_(self.staff["purchase"]).post(f"{BASE}hide/", {"ids": [item.id]}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(self.titles("popup/"), [])
        self.assertEqual(self.titles("popup/", self.staff["warehouse"]), ["停机维护"])
        read = AnnouncementRead.objects.get(user=self.staff["purchase"])
        self.assertAlmostEqual(
            (read.hidden_until - timezone.now()).total_seconds(), 7 * 24 * 3600, delta=60
        )
        AnnouncementRead.objects.update(hidden_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.titles("popup/"), ["停机维护"])

    def test_unread_count_and_read(self):
        first = self.make()
        self.make("second")
        self.make("future", starts_on=self.today + timedelta(days=1))
        user = self.staff["production"]
        count = lambda: self.as_(user).get(f"{BASE}unread-count/").data["data"]["unread"]
        self.assertEqual(count(), 2)
        self.as_(user).post(f"{BASE}{first.id}/read/")
        self.as_(user).post(f"{BASE}{first.id}/read/")
        self.assertEqual(count(), 1)
        rows = self.as_(user).get(BASE).data["data"]["items"]
        self.assertEqual({r["title"]: r["unread"] for r in rows}, {"停机维护": False, "second": True})


class TranslateTests(AnnouncementTestCase):
    def test_translates_title_and_body_without_saving(self):
        item = self.make("停机 & 维护")
        fake = lambda html, lang, user_id=None: f"KO:{html}"
        with mock.patch("apps.announcements.views.translate_html", side_effect=fake):
            res = self.as_(self.staff["purchase"]).post(
                f"{BASE}{item.id}/translate/", {"target_lang": "ko-KR"}, format="json"
            )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["data"]["title"], "KO:停机 & 维护")
        self.assertEqual(res.data["data"]["body_html"], "KO:<p>正文</p>")
        item.refresh_from_db()
        self.assertEqual(item.body_html, "<p>正文</p>")

    def test_bad_language_and_ai_not_configured(self):
        item = self.make()
        client = self.as_(self.staff["purchase"])
        url = f"{BASE}{item.id}/translate/"
        self.assertEqual(client.post(url, {"target_lang": "fr"}, format="json").status_code, 400)
        from apps.common.gemini_translate import GeminiNotConfiguredError

        with mock.patch("apps.announcements.views.translate_html", side_effect=GeminiNotConfiguredError("x")):
            res = client.post(url, {"target_lang": "ko-KR"}, format="json")
        self.assertEqual((res.status_code, res.data["code"]), (503, "GEMINI_NOT_CONFIGURED"))


class ManageTests(AnnouncementTestCase):
    def payload(self, **kw):
        return {"title": "T", "body_html": "<p>b</p>", "starts_on": str(self.today), "popup": True, **kw}

    def create(self, **kw):
        return self.as_(self.admin).post(f"{BASE}manage/", self.payload(**kw), format="json")

    def test_admin_only(self):
        for user in (*self.staff.values(), self.buyer):
            self.assertEqual(self.as_(user).get(f"{BASE}manage/").status_code, 403)
            self.assertEqual(self.as_(user).post(f"{BASE}manage/", self.payload(), format="json").status_code, 403)

    def test_create_update_delete_with_audit(self):
        res = self.create(link_url="https://example.com/a", body_html='<p onclick="x()">b</p><script>1</script>')
        self.assertEqual(res.status_code, 201, res.data)
        pk = res.data["data"]["id"]
        self.assertEqual(res.data["data"]["body_html"], "<p>b</p>")
        res = self.client.patch(f"{BASE}manage/{pk}/", {"title": "T2"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(self.client.delete(f"{BASE}manage/{pk}/").status_code, 200)
        actions = list(
            AuditLog.objects.filter(target_type="announcement").order_by("id").values_list("action", flat=True)
        )
        self.assertEqual(actions, ["create", "update", "delete"])

    def test_validation(self):
        for bad in (
            {"title": ""},
            {"title": "x" * 101},
            {"body_html": "<p><br></p>"},
            {"ends_on": str(self.today - timedelta(days=1))},
            {"link_url": "javascript:alert(1)"},
        ):
            self.assertEqual(self.create(**bad).status_code, 400, bad)
        self.assertEqual(Announcement.objects.count(), 0)

    def test_patch_cannot_put_end_before_existing_start(self):
        pk = self.create().data["data"]["id"]
        res = self.client.patch(
            f"{BASE}manage/{pk}/", {"ends_on": str(self.today - timedelta(days=1))}, format="json"
        )
        self.assertEqual(res.status_code, 400)

    def test_list_shows_state(self):
        self.make("run")
        self.make("wait", starts_on=self.today + timedelta(days=2))
        self.make("over", starts_on=self.today - timedelta(days=5), ends_on=self.today - timedelta(days=1))
        rows = self.as_(self.admin).get(f"{BASE}manage/").data["data"]["items"]
        self.assertEqual({r["title"]: r["state"] for r in rows}, {"run": "active", "wait": "pending", "over": "expired"})


class FileTests(AnnouncementTestCase):
    def upload(self, item, name="说明.pdf", content=b"%PDF-1"):
        return self.as_(self.admin).post(
            f"{BASE}manage/{item.id}/attachments/",
            {"file": SimpleUploadedFile(name, content)},
            format="multipart",
        )

    def test_attachment_download_rules(self):
        item = self.make()
        res = self.upload(item)
        self.assertEqual(res.status_code, 201, res.data)
        url = f"{BASE}attachments/{res.data['data']['id']}/download/"
        detail = self.as_(self.staff["purchase"]).get(f"{BASE}{item.id}/").data["data"]
        self.assertEqual([a["original_name"] for a in detail["attachments"]], ["说明.pdf"])
        self.assertNotIn("/media/", str(detail["attachments"]))
        self.assertEqual(b"".join(self.as_(self.staff["purchase"]).get(url).streaming_content), b"%PDF-1")
        self.assertEqual(self.as_(self.buyer).get(url).status_code, 403)
        self.assertEqual(APIClient().get(url).status_code, 401)
        Announcement.objects.update(starts_on=self.today + timedelta(days=1))
        self.assertEqual(self.as_(self.staff["purchase"]).get(url).status_code, 404)
        self.assertEqual(self.as_(self.admin).get(url).status_code, 200)

    def test_attachment_rejects_type_and_size(self):
        item = self.make()
        self.assertEqual(self.upload(item, "a.exe").status_code, 400)
        self.assertEqual(self.upload(item, "a.pdf", b"0" * (20 * 1024 * 1024 + 1)).status_code, 400)

    def test_deleting_removes_files(self):
        item = self.make()
        self.upload(item)
        name = AnnouncementAttachment.objects.get().file.name
        with self.captureOnCommitCallbacks(execute=True):
            self.as_(self.admin).delete(f"{BASE}manage/{item.id}/")
        self.assertFalse(default_storage.exists(name))

    def test_body_image_upload_and_orphan_scan(self):
        res = self.as_(self.admin).post(
            f"{BASE}manage/images/",
            {"file": SimpleUploadedFile("p.png", b"x", content_type="image/png")},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.data)
        url = res.data["data"]["url"]
        self.assertIn("rich_files/announcements/", url)
        self.make(body_html=f'<p><img src="{url}"></p>')
        attachment = self.upload(self.make("with-file"))
        self.assertEqual(attachment.status_code, 201)
        names = referencedObjectNames()
        self.assertTrue(any(n.startswith("rich_files/announcements/") for n in names))
        self.assertTrue(any(n.startswith("announcements/") for n in names))
        bad = self.client.post(
            f"{BASE}manage/images/", {"file": SimpleUploadedFile("a.pdf", b"x")}, format="multipart"
        )
        self.assertEqual(bad.status_code, 400)
