import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from openpyxl import load_workbook

from apps.hs_codes.models import HsCategory, HsCode, HsImportMeta, HsProductName, HsTariff

OFFICIAL_TARIFF_ROWS = 380216
BATCH_SIZE = 2000

SHEET_HEADERS = {
    "HS_CODES": (
        "hs_code",
        "name_ko_official",
        "name_en_official",
        "effective_from",
        "effective_to",
        "quantity_unit",
        "weight_unit",
        "description",
        "source_file",
    ),
    "PRODUCT_NAMES": (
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
    ),
    "HS_CATEGORIES": (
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
    ),
    "HS_TARIFFS": (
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
    ),
    "IMPORT_METADATA": (
        "dataset",
        "source_filename",
        "source_sheet",
        "rows_exported",
        "official_data_date",
        "note",
    ),
}

DATASET_SHEETS = {
    "codes": "HS_CODES",
    "names": "PRODUCT_NAMES",
    "categories": "HS_CATEGORIES",
    "tariffs": "HS_TARIFFS",
}

KOREAN_SHEETS = {
    "HS_CODES": "HS코드",
    "PRODUCT_NAMES": "표준품명",
    "HS_CATEGORIES": "품목분류",
    "HS_TARIFFS": "한중협정세율",
}

KOREAN_FIELDS = {
    "HS코드": "hs_code",
    "HS CODE": "hs_code",
    "공식 한국어 품명": "name_ko_official",
    "공식 영어 품명": "name_en_official",
    "시행일": "effective_from",
    "종료일": "effective_to",
    "수량 단위": "quantity_unit",
    "중량 단위": "weight_unit",
    "비고": "description",
    "출처 파일": "source_file",
    "품명 번호": "name_id",
    "한국어 규격": "spec_ko",
    "영어 규격": "spec_en",
    "규격 값": "spec_value",
    "상세": "detail",
    "유효 시작일": "valid_from",
    "유효 종료일": "valid_to",
    "용도 구분": "purpose_type",
    "HS 원장 일치": "in_hs_master",
    "2단위 류": "chapter_2",
    "4단위 호": "heading_4",
    "6단위 소호": "subheading_6",
    "10단위 세번": "item_10",
    "성질 대분류 코드": "nature_major_code",
    "성질 대분류명": "nature_major_name",
    "성질 중분류 코드": "nature_mid_code",
    "성질 중분류명": "nature_mid_name",
    "성질 소분류 코드": "nature_minor_code",
    "성질 소분류명": "nature_minor_name",
    "협정 구분": "agreement_name",
    "관세 구분 코드": "tariff_type",
    "세율 원본값": "rate_raw",
    "단위당 세액": "amount_per_unit",
    "기준가격": "base_price",
    "적용국가구분 코드": "country_scope_code",
    "용도세율구분 코드": "purpose_rate_code",
    "적용 시작일": "effective_from",
    "적용 종료일": "effective_to",
    "HS 원장 연결": "in_hs_master",
    "원본 출처": "source_file",
}


class HsImportError(Exception):
    pass


def normalize_hs_code(value):
    text = "" if value is None else str(value)
    digits = re.sub(r"[\s.\-]", "", text.strip())
    if digits.isdigit():
        return digits
    return ""


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _date(value, sheet, row_number, column):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError as exc:
        raise HsImportError(f"{sheet} 第 {row_number} 行 {column} 日期无效") from exc


def _decimal(value, sheet, row_number, column):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise HsImportError(f"{sheet} 第 {row_number} 行 {column} 不是数字") from exc


def _is_korean_workbook(workbook):
    return "HS코드" in workbook.sheetnames


def _korean_rows(workbook, logical_name):
    sheet_name = KOREAN_SHEETS[logical_name]
    if sheet_name not in workbook.sheetnames:
        raise HsImportError(f"缺少工作表 {sheet_name}")
    sheet = workbook[sheet_name]
    iterator = sheet.iter_rows(values_only=True)
    header = next(iterator, None)
    fields = [KOREAN_FIELDS.get(_text(cell)) for cell in (header or ())]
    missing = set(SHEET_HEADERS[logical_name]) - {name for name in fields if name}
    if missing:
        raise HsImportError(f"{sheet_name} 表头与标准文件不一致")
    for index, row in enumerate(iterator, start=2):
        if row is None or all(cell is None or cell == "" for cell in row):
            continue
        item = {}
        for pos, name in enumerate(fields):
            if not name:
                continue
            item[name] = row[pos] if pos < len(row) else None
        yield index, item


def _rows(workbook, sheet_name):
    if _is_korean_workbook(workbook):
        yield from _korean_rows(workbook, sheet_name)
        return
    if sheet_name not in workbook.sheetnames:
        raise HsImportError(f"缺少工作表 {sheet_name}")
    sheet = workbook[sheet_name]
    iterator = sheet.iter_rows(values_only=True)
    header = next(iterator, None)
    expected = SHEET_HEADERS[sheet_name]
    actual = tuple(_text(cell) for cell in (header or ()))
    if actual[: len(expected)] != expected:
        raise HsImportError(f"{sheet_name} 表头与标准文件不一致")
    for index, row in enumerate(iterator, start=2):
        if row is None or all(cell is None or cell == "" for cell in row):
            continue
        yield index, {name: row[pos] if pos < len(row) else None for pos, name in enumerate(expected)}


def _require_code(raw, sheet, row_number):
    code = normalize_hs_code(raw)
    if not code.isdigit() or not 4 <= len(code) <= 10:
        raise HsImportError(f"{sheet} 第 {row_number} 行 HS CODE 必须是 4 到 10 位数字")
    return code


def _read_metadata(workbook):
    rows = []
    for _index, item in _rows(workbook, "IMPORT_METADATA"):
        dataset = _text(item["dataset"])
        if not dataset:
            continue
        try:
            exported = int(item["rows_exported"] or 0)
        except (TypeError, ValueError) as exc:
            raise HsImportError(f"IMPORT_METADATA 的 {dataset} 行数不是整数") from exc
        rows.append(
            {
                "dataset": dataset,
                "source_filename": _text(item["source_filename"]),
                "source_sheet": _text(item["source_sheet"]),
                "rows_exported": exported,
                "official_data_date": _text(item["official_data_date"]),
                "note": _text(item["note"]),
            }
        )
    found = {item["dataset"] for item in rows}
    missing = [name for name in DATASET_SHEETS if name not in found]
    if missing:
        raise HsImportError("IMPORT_METADATA 缺少数据集：" + "、".join(missing))
    return rows


def _validate(workbook, metadata):
    expected = {item["dataset"]: item["rows_exported"] for item in metadata}
    counts = {}
    codes = set()

    for index, item in _rows(workbook, "HS_CODES"):
        code = _require_code(item["hs_code"], "HS_CODES", index)
        if code in codes:
            raise HsImportError(f"HS_CODES 第 {index} 行编码重复：{code}")
        codes.add(code)
        _date(item["effective_from"], "HS_CODES", index, "effective_from")
        _date(item["effective_to"], "HS_CODES", index, "effective_to")
    counts["codes"] = len(codes)

    name_count = 0
    for index, item in _rows(workbook, "PRODUCT_NAMES"):
        _require_code(item["hs_code"], "PRODUCT_NAMES", index)
        if not _text(item["name_id"]):
            raise HsImportError(f"PRODUCT_NAMES 第 {index} 行缺少 name_id")
        _date(item["valid_from"], "PRODUCT_NAMES", index, "valid_from")
        _date(item["valid_to"], "PRODUCT_NAMES", index, "valid_to")
        name_count += 1
    counts["names"] = name_count

    category_codes = set()
    for index, item in _rows(workbook, "HS_CATEGORIES"):
        code = _require_code(item["hs_code"], "HS_CATEGORIES", index)
        if code in category_codes:
            raise HsImportError(f"HS_CATEGORIES 第 {index} 行编码重复：{code}")
        category_codes.add(code)
    counts["categories"] = len(category_codes)

    tariff_count = 0
    for index, item in _rows(workbook, "HS_TARIFFS"):
        _require_code(item["hs_code"], "HS_TARIFFS", index)
        _decimal(item["rate_raw"], "HS_TARIFFS", index, "rate_raw")
        _decimal(item["amount_per_unit"], "HS_TARIFFS", index, "amount_per_unit")
        _decimal(item["base_price"], "HS_TARIFFS", index, "base_price")
        _date(item["effective_from"], "HS_TARIFFS", index, "effective_from")
        _date(item["effective_to"], "HS_TARIFFS", index, "effective_to")
        tariff_count += 1
    counts["tariffs"] = tariff_count

    for dataset, actual in counts.items():
        if dataset not in expected:
            continue
        if actual != expected[dataset]:
            raise HsImportError(f"{DATASET_SHEETS[dataset]} 行数 {actual} 与导入说明 {expected[dataset]} 不一致")
    return counts


def _code_row(index, item):
    return HsCode(
        hs_code=_require_code(item["hs_code"], "HS_CODES", index),
        name_ko_official=_text(item["name_ko_official"]),
        name_en_official=_text(item["name_en_official"]),
        effective_from=_date(item["effective_from"], "HS_CODES", index, "effective_from"),
        effective_to=_date(item["effective_to"], "HS_CODES", index, "effective_to"),
        quantity_unit=_text(item["quantity_unit"]),
        weight_unit=_text(item["weight_unit"]),
        description=_text(item["description"]),
        source_file=_text(item["source_file"]),
    )


def _name_row(index, item):
    return HsProductName(
        hs_code=_require_code(item["hs_code"], "PRODUCT_NAMES", index),
        name_id=_text(item["name_id"]),
        name_ko_official=_text(item["name_ko_official"]),
        name_en_official=_text(item["name_en_official"]),
        spec_ko=_text(item["spec_ko"]),
        spec_en=_text(item["spec_en"]),
        spec_value=_text(item["spec_value"]),
        detail=_text(item["detail"]),
        valid_from=_date(item["valid_from"], "PRODUCT_NAMES", index, "valid_from"),
        valid_to=_date(item["valid_to"], "PRODUCT_NAMES", index, "valid_to"),
        purpose_type=_text(item["purpose_type"]),
        in_hs_master=_text(item["in_hs_master"]),
        source_file=_text(item["source_file"]),
    )


def _category_row(index, item):
    return HsCategory(
        hs_code=_require_code(item["hs_code"], "HS_CATEGORIES", index),
        chapter_2=_text(item["chapter_2"]),
        heading_4=_text(item["heading_4"]),
        subheading_6=_text(item["subheading_6"]),
        item_10=_text(item["item_10"]),
        nature_major_code=_text(item["nature_major_code"]),
        nature_major_name=_text(item["nature_major_name"]),
        nature_mid_code=_text(item["nature_mid_code"]),
        nature_mid_name=_text(item["nature_mid_name"]),
        nature_minor_code=_text(item["nature_minor_code"]),
        nature_minor_name=_text(item["nature_minor_name"]),
        in_hs_master=_text(item["in_hs_master"]),
        source_file=_text(item["source_file"]),
    )


def _tariff_row(index, item):
    return HsTariff(
        hs_code=_require_code(item["hs_code"], "HS_TARIFFS", index),
        tariff_type=_text(item["tariff_type"]),
        rate_raw=_decimal(item["rate_raw"], "HS_TARIFFS", index, "rate_raw"),
        amount_per_unit=_decimal(item["amount_per_unit"], "HS_TARIFFS", index, "amount_per_unit"),
        base_price=_decimal(item["base_price"], "HS_TARIFFS", index, "base_price"),
        country_scope_code=_text(item["country_scope_code"]),
        purpose_rate_code=_text(item["purpose_rate_code"]),
        effective_from=_date(item["effective_from"], "HS_TARIFFS", index, "effective_from"),
        effective_to=_date(item["effective_to"], "HS_TARIFFS", index, "effective_to"),
        in_hs_master=_text(item["in_hs_master"]),
        source_file=_text(item["source_file"]),
        agreement_name=_text(item.get("agreement_name")),
    )


def _write_batches(model, rows):
    batch = []
    for row in rows:
        batch.append(row)
        if len(batch) >= BATCH_SIZE:
            model.objects.bulk_create(batch)
            batch = []
    if batch:
        model.objects.bulk_create(batch)


def _open(path):
    return load_workbook(path, read_only=True, data_only=True)


def _korean_notes(workbook):
    if "데이터안내" not in workbook.sheetnames:
        raise HsImportError("缺少工作表 데이터안내")
    sheet = workbook["데이터안내"]
    expected = None
    note = ""
    version = ""
    for row in sheet.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        key = _text(row[0])
        value = row[1] if len(row) > 1 else None
        if key == "세율 레코드 합계":
            try:
                expected = int(value)
            except (TypeError, ValueError) as exc:
                raise HsImportError("데이터안내 的税率合计不是整数") from exc
        elif key == "관세 범위":
            note = _text(value)
        elif key == "자료 버전":
            version = _text(value)
    if expected is None:
        raise HsImportError("데이터안내 缺少税率合计")
    return expected, note, version


def _korean_metadata(counts, note, version):
    sheets = {
        "codes": "HS코드",
        "names": "표준품명",
        "categories": "품목분류",
        "tariffs": "한중협정세율",
    }
    return [
        {
            "dataset": dataset,
            "source_filename": "HS CODE.xlsx",
            "source_sheet": sheets[dataset],
            "rows_exported": counts[dataset],
            "official_data_date": version,
            "note": note if dataset == "tariffs" else "",
        }
        for dataset in sheets
    ]


def _prepare(workbook):
    if not _is_korean_workbook(workbook):
        metadata = _read_metadata(workbook)
        counts = _validate(workbook, metadata)
        return metadata, counts, ""
    expected, note, version = _korean_notes(workbook)
    counts = _validate(workbook, [])
    if counts["tariffs"] != expected:
        raise HsImportError(f"한중협정세율 行数 {counts['tariffs']} 与导入说明 {expected} 不一致")
    return _korean_metadata(counts, note, version), counts, note


def inspect_hs_workbook(path):
    workbook = _open(path)
    try:
        metadata, counts, note = _prepare(workbook)
    finally:
        workbook.close()
    return {
        "format": "korean" if any(item["source_sheet"] == "HS코드" for item in metadata) else "english",
        "counts": counts,
        "tariff_note": note,
        "official_data_date": next((item["official_data_date"] for item in metadata if item["dataset"] == "codes"), ""),
    }


def import_hs_workbook(path, *, dry_run=False):
    workbook = _open(path)
    try:
        metadata, counts, _note = _prepare(workbook)
    finally:
        workbook.close()
    tariff_label = f"（标准快照 {OFFICIAL_TARIFF_ROWS}）" if not _note else ""
    lines = [
        f"HS_CODES {counts['codes']}",
        f"PRODUCT_NAMES {counts['names']}",
        f"HS_CATEGORIES {counts['categories']}",
        f"HS_TARIFFS {counts['tariffs']}{tariff_label}",
    ]
    if dry_run:
        lines.append("dry-run：未写入数据库")
        return lines
    workbook = _open(path)
    try:
        with transaction.atomic():
            HsTariff.objects.all().delete()
            HsProductName.objects.all().delete()
            HsCategory.objects.all().delete()
            HsCode.objects.all().delete()
            HsImportMeta.objects.all().delete()
            _write_batches(HsCode, (_code_row(index, item) for index, item in _rows(workbook, "HS_CODES")))
            _write_batches(HsProductName, (_name_row(index, item) for index, item in _rows(workbook, "PRODUCT_NAMES")))
            _write_batches(HsCategory, (_category_row(index, item) for index, item in _rows(workbook, "HS_CATEGORIES")))
            _write_batches(HsTariff, (_tariff_row(index, item) for index, item in _rows(workbook, "HS_TARIFFS")))
            HsImportMeta.objects.bulk_create([HsImportMeta(**item) for item in metadata])
    finally:
        workbook.close()
    lines.append("已替换当前快照")
    return lines


def search_codes(query):
    text = (query or "").strip()
    compact = re.sub(r"[\s.\-]", "", text)
    code_query = bool(compact) and compact.isdigit()
    digits = compact if code_query else ""
    if code_query:
        matches = list(
            HsCode.objects.filter(hs_code__startswith=digits).values_list("hs_code", "name_ko_official", "name_en_official")
        )
        official = set()
    elif text:
        official_rows = HsCode.objects.filter(
            Q(name_ko_official__icontains=text) | Q(name_en_official__icontains=text)
        ).values_list("hs_code", "name_ko_official", "name_en_official")
        official = {row[0] for row in official_rows}
        named = set(
            HsProductName.objects.filter(
                Q(name_ko_official__icontains=text) | Q(name_en_official__icontains=text)
            ).values_list("hs_code", flat=True)
        )
        rows = {
            row[0]: row
            for row in HsCode.objects.filter(hs_code__in=official | named).values_list(
                "hs_code", "name_ko_official", "name_en_official"
            )
        }
        matches = list(rows.values())
    else:
        matches = []

    def sort_key(row):
        code = row[0]
        if code_query and code == digits:
            return (0, code)
        if code_query and code.startswith(digits):
            return (1, code)
        if code in official:
            return (2, code)
        return (3, code)

    matches.sort(key=sort_key)
    return matches


def category_tree(prefix):
    prefix = normalize_hs_code(prefix) if prefix else ""
    if prefix and len(prefix) not in (2, 4, 6):
        raise ValueError("分类前缀只能是 2、4 或 6 位")
    codes = list(
        HsCode.objects.filter(hs_code__startswith=prefix).values_list("hs_code", "name_ko_official", "name_en_official")
    )
    categories = {
        item.hs_code: item
        for item in HsCategory.objects.filter(hs_code__startswith=prefix)
    }
    if len(prefix) == 4:
        return _tree_from_heading(codes, categories)
    if not prefix:
        # HS 没有第 00 章：这类编码是源文件里 7~9 位的中间级条目被左侧补零而来
        codes = [row for row in codes if not row[0].startswith("00")]
    if len(prefix) == 6:
        return [_leaf(code, ko, en, categories.get(code)) for code, ko, en in codes]
    label_field = "chapter_2" if not prefix else "heading_4"
    next_len = 2 if not prefix else 4
    return _group(codes, categories, next_len, label_field)


def _group(codes, categories, next_len, label_field):
    buckets = {}
    for code, _ko, _en in codes:
        key = code[:next_len]
        bucket = buckets.setdefault(key, {"code": key, "name": "", "has_children": True, "count": 0})
        bucket["count"] += 1
        category = categories.get(code)
        label = getattr(category, label_field, "") if category else ""
        if label and not bucket["name"]:
            bucket["name"] = label
    return [buckets[key] for key in sorted(buckets)]


def _tree_from_heading(codes, categories):
    groups = {}
    leaves = []
    for code, ko, en in codes:
        category = categories.get(code)
        subheading = (category.subheading_6 if category else "") or ""
        if subheading.strip():
            key = code[:6]
            bucket = groups.setdefault(key, {"code": key, "name": subheading, "has_children": True, "count": 0})
            bucket["count"] += 1
        else:
            leaves.append(_leaf(code, ko, en, category))
    return [groups[key] for key in sorted(groups)] + leaves


def _leaf(code, name_ko, name_en, category):
    name = ""
    if category and category.item_10:
        name = category.item_10
    elif name_ko:
        name = name_ko
    else:
        name = name_en
    return {"code": code, "name": name, "has_children": False, "count": 1}


def tariff_queryset(hs_code, *, on_date=None, include_all=False):
    qs = HsTariff.objects.filter(hs_code=hs_code)
    if include_all or on_date is None:
        return qs
    return qs.filter(
        Q(effective_from__isnull=True) | Q(effective_from__lte=on_date),
        Q(effective_to__isnull=True) | Q(effective_to__gte=on_date),
    )


def local_today():
    return timezone.localdate()
