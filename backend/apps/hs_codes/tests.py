import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.hs_codes.models import HsCode, HsImportMeta, HsTariff
from apps.hs_codes.services import normalize_hs_code

User = get_user_model()

CODE_HEADER = [
    "hs_code",
    "name_ko_official",
    "name_en_official",
    "effective_from",
    "effective_to",
    "quantity_unit",
    "weight_unit",
    "description",
    "source_file",
]
NAME_HEADER = [
    "hs_code",
    "name_id",
    "name_ko_official",
    "name_en_official",
    "spec_ko",
    "spec_en",
    "spec_value",
    "detail",
    "valid_from",
    "valid_to",
    "purpose_type",
    "in_hs_master",
    "source_file",
]
CATEGORY_HEADER = [
    "hs_code",
    "chapter_2",
    "heading_4",
    "subheading_6",
    "item_10",
    "nature_major_code",
    "nature_major_name",
    "nature_mid_code",
    "nature_mid_name",
    "nature_minor_code",
    "nature_minor_name",
    "in_hs_master",
    "source_file",
]
TARIFF_HEADER = [
    "hs_code",
    "tariff_type",
    "rate_raw",
    "amount_per_unit",
    "base_price",
    "country_scope_code",
    "purpose_rate_code",
    "effective_from",
    "effective_to",
    "in_hs_master",
    "source_file",
]
META_HEADER = [
    "dataset",
    "source_filename",
    "source_sheet",
    "rows_exported",
    "official_data_date",
    "note",
]


def workbook_file(path, sheets):
    workbook = Workbook()
    first = True
    default = workbook.active
    for name, rows in sheets.items():
        sheet = default if first else workbook.create_sheet(name)
        if first:
            sheet.title = name
            first = False
        for row in rows:
            sheet.append(row)
    workbook.save(path)


def sample_sheets(*, bad_header=False, tariff_rows=None):
    codes = [
        ["0101211000", "농가 사육용", "For farm breeding", "2013-01-01", "2026-12-31", "U", "KG", "", "codes.xlsx"],
        ["0101291000", "경주말", "Horses for racing", "2012-01-01", "2026-12-31", "U", "KG", "", "codes.xlsx"],
        ["0101900000", "기타", "Other", "2012-01-01", "2026-12-31", "", "", "", "codes.xlsx"],
    ]
    names = [
        ["0101900000", "01", "노새", "Mule", "", "", "", "", "2023-03-16", "2099-12-31", "기타세번", "YES", "names.xlsx"],
    ]
    categories = [
        ["0101211000", "제1류 살아 있는 동물", "말", "번식용", "농가 사육용", "1", "소비재", "", "", "", "", "YES", "cat.xlsx"],
        ["0101291000", "제1류 살아 있는 동물", "말", "", "경주말", "1", "소비재", "", "", "", "", "YES", "cat.xlsx"],
    ]
    tariffs = tariff_rows or [
        ["0101211000", "A", 0, None, None, "1", None, "2026-01-01", "2026-12-31", "YES", "tariff.xlsx"],
        ["0101211000", "FCN1", 8, None, None, "2", None, "2026-01-01", "2026-12-31", "YES", "tariff.xlsx"],
        ["0101291000", "A", 8.5, None, None, "1", None, "2020-01-01", "2020-12-31", "YES", "tariff.xlsx"],
    ]
    meta = [
        ["codes", "codes.xlsx", "Sheet 1", len(codes), "2026-01-01", ""],
        ["names", "names.xlsx", "1.1", len(names), "2026-01-01", ""],
        ["categories", "cat.xlsx", "2026", len(categories), "2026", ""],
        ["tariffs", "tariff.xlsx", "2.12", len(tariffs), "2026-02-11", ""],
    ]
    header = ["wrong"] if bad_header else CODE_HEADER
    return {
        "HS_CODES": [header, *codes],
        "PRODUCT_NAMES": [NAME_HEADER, *names],
        "HS_CATEGORIES": [CATEGORY_HEADER, *categories],
        "HS_TARIFFS": [TARIFF_HEADER, *tariffs],
        "IMPORT_METADATA": [META_HEADER, *meta],
    }


class NormalizeTests(TestCase):
    def test_separators_keep_leading_zero(self):
        self.assertEqual(normalize_hs_code("0101.21-1000"), "0101211000")
        self.assertEqual(normalize_hs_code("0101 21 1000"), "0101211000")


class ImportCommandTests(TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def test_dry_run_does_not_write(self):
        path = self._path("dry.xlsx")
        workbook_file(path, sample_sheets())
        call_command("import_hs_data", path, "--dry-run")
        self.assertEqual(HsCode.objects.count(), 0)

    def test_import_replaces_and_bad_file_rolls_back(self):
        good = self._path("good.xlsx")
        workbook_file(good, sample_sheets())
        call_command("import_hs_data", good)
        self.assertEqual(HsCode.objects.count(), 3)
        self.assertEqual(HsTariff.objects.filter(hs_code="0101211000").count(), 2)
        bad = self._path("bad.xlsx")
        workbook_file(bad, sample_sheets(bad_header=True))
        with self.assertRaises(CommandError):
            call_command("import_hs_data", bad)
        self.assertEqual(HsCode.objects.count(), 3)
        self.assertEqual(HsImportMeta.objects.count(), 4)

    def test_korean_bad_header_keeps_existing_rows(self):
        good = self._path("good-before-korean.xlsx")
        workbook_file(good, sample_sheets())
        call_command("import_hs_data", good)
        bad = self._path("bad-korean.xlsx")
        workbook_file(bad, {"HS코드": [["wrong"]], "데이터안내": [["항목", "설명"]]})
        with self.assertRaises(CommandError):
            call_command("import_hs_data", bad)
        self.assertEqual(HsCode.objects.count(), 3)

    def _path(self, name):
        return str(Path(self.directory.name) / name)


class HsApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="hs_admin", password="pass", role="admin")
        customer = Customer.objects.create(name="HS客户")
        self.customer_user = User.objects.create_user(
            username="hs_customer", password="pass", role="customer", customer=customer
        )
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        path = str(Path(self.directory.name) / "hs-api.xlsx")
        workbook_file(path, sample_sheets())
        call_command("import_hs_data", path)
        for index in range(20):
            HsCode.objects.create(
                hs_code=f"0199999{index:03d}",
                name_ko_official="추가",
                name_en_official=f"Extra {index}",
            )
        self.client.force_authenticate(self.admin)

    def test_code_search_normalizes_and_paginates(self):
        exact = self.client.get("/api/hs/search/", {"q": "0101.21-1000"})
        self.assertEqual(exact.status_code, 200)
        self.assertEqual(exact.data["data"]["items"][0]["hs_code"], "0101211000")
        spaced = self.client.get("/api/hs/search/", {"q": "0101 21 1000"})
        self.assertEqual(spaced.data["data"]["items"][0]["hs_code"], "0101211000")
        page = self.client.get("/api/hs/search/", {"q": "01", "page_size": 20})
        self.assertEqual(page.data["data"]["pagination"]["page_size"], 20)
        self.assertGreater(page.data["data"]["pagination"]["count"], 20)
        self.assertEqual(len(page.data["data"]["items"]), 20)

    def test_name_search_includes_standard_name_only(self):
        racing = self.client.get("/api/hs/search/", {"q": "Horses for racing"})
        self.assertEqual(racing.data["data"]["items"][0]["hs_code"], "0101291000")
        korean = self.client.get("/api/hs/search/", {"q": "경주말"})
        self.assertEqual(korean.data["data"]["items"][0]["hs_code"], "0101291000")
        mule = self.client.get("/api/hs/search/", {"q": "Mule"})
        self.assertEqual(mule.data["data"]["items"][0]["hs_code"], "0101900000")

    def test_customer_is_forbidden(self):
        self.client.force_authenticate(self.customer_user)
        res = self.client.get("/api/hs/search/", {"q": "0101211000"})
        self.assertEqual(res.status_code, 403)

    def test_tree_skips_blank_subheading(self):
        root = self.client.get("/api/hs/tree/")
        self.assertEqual(root.status_code, 200)
        codes = {item["code"] for item in root.data["data"]["items"]}
        self.assertIn("01", codes)
        heading = self.client.get("/api/hs/tree/", {"prefix": "0101"})
        by_code = {item["code"]: item for item in heading.data["data"]["items"]}
        self.assertTrue(by_code["010121"]["has_children"])
        self.assertFalse(by_code["0101291000"]["has_children"])

    def test_tree_root_has_no_chapter_00(self):
        # 源文件里 7~9 位的中间级条目会被左侧补零成 10 位，它们不是“第 00 章”
        HsCode.objects.create(hs_code="0000307992", name_ko_official="건조한 것")
        root = self.client.get("/api/hs/tree/")
        codes = {item["code"] for item in root.data["data"]["items"]}
        self.assertNotIn("00", codes)
        self.assertIn("01", codes)

    def test_tariffs_keep_multiple_rows_and_filter_date(self):
        current = self.client.get("/api/hs/codes/0101211000/tariffs/", {"date": "2026-06-01"})
        self.assertEqual(len(current.data["data"]["items"]), 2)
        expired = self.client.get("/api/hs/codes/0101291000/tariffs/", {"date": "2026-06-01"})
        self.assertEqual(expired.data["data"]["items"], [])
        historical = self.client.get("/api/hs/codes/0101291000/tariffs/", {"all": "1"})
        self.assertEqual(len(historical.data["data"]["items"]), 1)
        self.assertEqual(historical.data["data"]["items"][0]["rate_raw"], "8.5000")

    def test_missing_tariff_is_empty(self):
        res = self.client.get("/api/hs/codes/0101900000/tariffs/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["data"]["items"], [])
