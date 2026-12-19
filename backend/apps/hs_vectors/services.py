import json
import logging
import re
import time

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from pgvector.django import CosineDistance

from apps.common.gemini_translate import GeminiNotConfiguredError, GeminiRateLimitError, GeminiTranslateError
from apps.hs_codes.models import HsCategory, HsCode, HsImportMeta, HsProductName
from apps.hs_codes.services import search_codes
from apps.hs_vectors.models import HsCodeVector, HsVectorBatch

logger = logging.getLogger(__name__)

SOURCE_TEXT_LIMIT = 4000
EMBED_BATCH = 100
VECTOR_LIMIT = 50


class HsAiError(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class RecommendDisabled(HsAiError):
    def __init__(self):
        super().__init__("disabled")


def current_snapshot_key():
    meta = HsImportMeta.objects.filter(dataset="codes").order_by("-imported_at").first()
    if meta is None or meta.imported_at is None:
        return ""
    return meta.imported_at.isoformat()


def vector_enabled():
    return "hs_vector" in settings.DATABASES


def vector_status():
    if not vector_enabled():
        return {"ready": False, "reason": "vector_unavailable"}
    snapshot = current_snapshot_key()
    batch = HsVectorBatch.objects.filter(is_current=True, status="ready").first()
    if batch is None:
        return {"ready": False, "reason": "vector_missing"}
    if batch.snapshot_key != snapshot:
        return {"ready": False, "reason": "snapshot_mismatch"}
    return {"ready": True, "reason": "", "batch_id": batch.id}


def _documents():
    categories = {item.hs_code: item for item in HsCategory.objects.all()}
    names = {}
    for code, name_ko, name_en in HsProductName.objects.values_list("hs_code", "name_ko_official", "name_en_official"):
        label = " ".join(part for part in (name_ko, name_en) if part)
        bucket = names.setdefault(code, [])
        if label and label not in bucket and len(bucket) < 8:
            bucket.append(label)
    documents = []
    for code in HsCode.objects.all().order_by("hs_code"):
        category = categories.get(code.hs_code)
        parts = [code.hs_code]
        if category is not None:
            parts.extend([category.chapter_2, category.heading_4, category.subheading_6, category.item_10])
        parts.extend([code.name_ko_official, code.name_en_official, *names.get(code.hs_code, [])])
        text = "\n".join(part.strip() for part in parts if part and str(part).strip())
        documents.append((code.hs_code, text[:SOURCE_TEXT_LIMIT]))
    return documents


def _default_embedder(texts, task_type):
    from apps.common.system_settings import aiConfig
    import google.generativeai as genai

    config = aiConfig()
    if not config["api_key"]:
        raise GeminiNotConfiguredError("Gemini API key not configured")
    genai.configure(api_key=config["api_key"])
    result = genai.embed_content(
        model=settings.HS_EMBEDDING_MODEL,
        content=texts,
        task_type=task_type,
        output_dimensionality=settings.HS_EMBEDDING_DIM,
    )
    embedding = result["embedding"]
    if embedding and isinstance(embedding[0], (int, float)):
        return [embedding]
    return embedding


def rebuild_hs_vectors(*, dry_run=False, embedder=None):
    documents = _documents()
    summary = {
        "count": len(documents),
        "average_length": int(sum(len(text) for _code, text in documents) / len(documents)) if documents else 0,
        "batches": (len(documents) + EMBED_BATCH - 1) // EMBED_BATCH if documents else 0,
    }
    if dry_run:
        summary["dry_run"] = True
        return summary
    if not vector_enabled():
        raise HsAiError("vector_unavailable")
    snapshot = current_snapshot_key()
    if not snapshot:
        raise HsAiError("snapshot_missing")
    embed = embedder or _default_embedder
    batch = HsVectorBatch.objects.create(
        snapshot_key=snapshot,
        model_name=settings.HS_EMBEDDING_MODEL,
        dimensions=settings.HS_EMBEDDING_DIM,
        status="building",
    )
    try:
        for start in range(0, len(documents), EMBED_BATCH):
            chunk = documents[start : start + EMBED_BATCH]
            vectors = _embed_with_retry(embed, [text for _code, text in chunk], "retrieval_document")
            if len(vectors) != len(chunk):
                raise HsAiError("embedding_count_mismatch")
            HsCodeVector.objects.bulk_create(
                [
                    HsCodeVector(
                        batch=batch,
                        hs_code=code,
                        embedding=vector,
                        source_text=text,
                    )
                    for (code, text), vector in zip(chunk, vectors)
                ]
            )
        stored = batch.vectors.count()
        if stored != len(documents):
            raise HsAiError("row_count_mismatch")
        batch.row_count = stored
        batch.status = "ready"
        batch.finished_at = timezone.now()
        batch.save(update_fields=["row_count", "status", "finished_at"])
        _activate(batch)
    except Exception as exc:
        batch.status = "failed"
        batch.error_message = str(exc)[:500]
        batch.finished_at = timezone.now()
        batch.save(update_fields=["status", "error_message", "finished_at"])
        logger.exception("hs vector rebuild failed batch_id=%s", batch.id)
        raise
    summary["batch_id"] = batch.id
    summary["ready"] = True
    return summary


def _embed_with_retry(embedder, texts, task_type):
    delay = 1
    last_error = None
    for _attempt in range(3):
        try:
            return embedder(texts, task_type)
        except Exception as exc:
            last_error = exc
            time.sleep(delay)
            delay *= 2
    raise HsAiError("embedding_failed") from last_error


def _activate(batch):
    from django.db import transaction

    with transaction.atomic(using="hs_vector"):
        HsVectorBatch.objects.filter(is_current=True).exclude(pk=batch.pk).update(is_current=False)
        batch.is_current = True
        batch.save(update_fields=["is_current"])
        HsVectorBatch.objects.exclude(pk=batch.pk).delete()


def _rate_limited(user_id):
    if user_id is None:
        return False
    limit = settings.HS_AI_RATE_LIMIT
    window = settings.HS_AI_RATE_WINDOW
    key = f"hs_ai:rate:{user_id}"
    cache.add(key, 0, timeout=window)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window)
        count = 1
    return count > limit


def _strip_json(raw):
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    if not text.startswith("{") and "{" in text:
        start = text.find("{")
        end = text.rfind("}")
        if end > start:
            text = text[start : end + 1]
    return text


def parse_rewrite(raw):
    try:
        parsed = json.loads(_strip_json(raw))
    except json.JSONDecodeError as exc:
        raise HsAiError("rewrite_invalid") from exc
    if not isinstance(parsed, dict):
        raise HsAiError("rewrite_invalid")

    def words(key):
        value = parsed.get(key) or []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if str(item).strip()][:5]

    chapters = []
    for item in words("chapters"):
        digits = re.sub(r"\D", "", item)
        if len(digits) == 4 and digits not in chapters:
            chapters.append(digits)
    return {"ko": words("ko"), "en": words("en"), "chapters": chapters[:5]}


def parse_recommendation(raw, allowed):
    try:
        parsed = json.loads(_strip_json(raw))
    except json.JSONDecodeError as exc:
        raise HsAiError("recommendation_invalid") from exc
    items = parsed.get("items") if isinstance(parsed, dict) else None
    if not isinstance(items, list):
        raise HsAiError("recommendation_invalid")
    chosen = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        code = re.sub(r"\D", "", str(item.get("hs_code") or ""))
        reason = str(item.get("reason") or "").strip()
        if code not in allowed or not reason or code in seen:
            continue
        missing = item.get("missing_info") or []
        if not isinstance(missing, list):
            missing = []
        chosen.append(
            {
                "hs_code": code,
                "reason": reason,
                "missing_info": [str(entry).strip() for entry in missing if str(entry).strip()][:5],
            }
        )
        seen.add(code)
        if len(chosen) == 3:
            break
    return chosen


def _generate(prompt):
    import json

    from apps.common.ai_client import AiNotConfiguredError, AiRequestError, generateJson, generateText
    from apps.common.system_settings import aiConfig

    config = aiConfig()
    if not config["api_key"]:
        raise GeminiNotConfiguredError("AI API key not configured")
    try:
        data = generateJson(prompt, ai_config=config)
        return json.dumps(data, ensure_ascii=False)
    except AiNotConfiguredError as exc:
        raise GeminiNotConfiguredError(str(exc)) from exc
    except Exception:
        logger.info("hs ai json mode unavailable, retry plain text")
        try:
            return generateText(prompt, ai_config=config)
        except (AiNotConfiguredError, AiRequestError) as exc:
            raise GeminiNotConfiguredError(str(exc)) from exc


def _rewrite(text, rewriter=None):
    if rewriter is not None:
        return rewriter(text)
    cache_key = f"hs_ai:rewrite:{text.strip().lower()}"
    cached = cache.get(cache_key)
    if isinstance(cached, dict) and "ko" in cached and "en" in cached:
        return cached
    prompt = (
        "把用户的 HS CODE 查询改写成检索条件。只返回 JSON，不要解释。\n"
        '格式：{"ko":["韩文关键词"],"en":["英文关键词"],"chapters":["4位数字章节"]}\n'
        "ko 和 en 各最多 5 个。chapters 最多 5 个，只能是 4 位数字。不要编造 10 位编码。\n"
        f"查询：{text}"
    )
    parsed = parse_rewrite(_generate(prompt))
    cache.set(cache_key, parsed, timeout=86400)
    return parsed


def _filter_chapters(chapters):
    kept = []
    for chapter in chapters:
        if HsCode.objects.filter(hs_code__startswith=chapter).exists():
            kept.append(chapter)
    return kept


def _fuse(keyword_groups, vector_codes, chapters):
    ranks = {}
    sources = {}
    for codes in keyword_groups:
        for index, code in enumerate(codes):
            ranks.setdefault(code, {})
            ranks[code]["keyword"] = min(ranks[code].get("keyword", 10**9), index)
            sources.setdefault(code, set()).add("keyword")
    for index, code in enumerate(vector_codes):
        ranks.setdefault(code, {})
        ranks[code]["vector"] = index
        sources.setdefault(code, set()).add("vector")
    existing = set(HsCode.objects.filter(hs_code__in=list(ranks)).values_list("hs_code", flat=True))

    def sort_key(code):
        score = 0
        if "keyword" in ranks[code]:
            score += 1 / (60 + ranks[code]["keyword"])
        if "vector" in ranks[code]:
            score += 1 / (60 + ranks[code]["vector"])
        if any(code.startswith(chapter) for chapter in chapters):
            score += 0.01
        return (-score, code)

    ordered = sorted((code for code in ranks if code in existing), key=sort_key)
    return ordered, {code: sorted(sources[code]) for code in ordered}


def _vector_codes(text, embedder):
    status = vector_status()
    if not status["ready"]:
        return [], status["reason"]
    embed = embedder or _default_embedder
    vector = _embed_with_retry(embed, [text], "retrieval_query")[0]
    batch = HsVectorBatch.objects.get(pk=status["batch_id"])
    codes = list(
        HsCodeVector.objects.filter(batch=batch)
        .order_by(CosineDistance("embedding", vector))
        .values_list("hs_code", flat=True)[:VECTOR_LIMIT]
    )
    return codes, ""


def collect_candidates(text, *, user_id=None, embedder=None, rewriter=None):
    query = (text or "").strip()
    payload = {
        "mode": "ai",
        "fallback_reason": "",
        "vector_reason": "",
        "keywords": {"ko": [], "en": []},
        "chapters": [],
        "codes": [],
    }
    if not query:
        return payload
    if _rate_limited(user_id):
        payload["mode"] = "fallback"
        payload["fallback_reason"] = "rate_limited"
        payload["codes"] = [row[0] for row in search_codes(query)]
        return payload
    try:
        rewritten = _rewrite(query, rewriter)
    except (GeminiNotConfiguredError, GeminiTranslateError, GeminiRateLimitError, HsAiError, Exception) as exc:
        logger.info("hs ai rewrite fallback reason=%s", exc.__class__.__name__)
        payload["mode"] = "fallback"
        payload["fallback_reason"] = exc.reason if isinstance(exc, HsAiError) else "ai_unavailable"
        payload["codes"] = [row[0] for row in search_codes(query)]
        return payload
    chapters = _filter_chapters(rewritten["chapters"])
    payload["keywords"] = {"ko": rewritten["ko"], "en": rewritten["en"]}
    payload["chapters"] = chapters
    groups = []
    for word in rewritten["ko"] + rewritten["en"]:
        groups.append([row[0] for row in search_codes(word)])
    if not groups:
        groups.append([row[0] for row in search_codes(query)])
    try:
        vector_codes, vector_reason = _vector_codes(query, embedder)
    except Exception as exc:
        logger.info("hs vector search skipped reason=%s", exc.__class__.__name__)
        vector_codes, vector_reason = [], "vector_unavailable"
    payload["vector_reason"] = vector_reason
    ordered, _sources = _fuse(groups, vector_codes, chapters)
    payload["codes"] = ordered
    payload["sources"] = _sources
    return payload


def hydrate_codes(codes):
    rows = {
        code: (name_ko, name_en)
        for code, name_ko, name_en in HsCode.objects.filter(hs_code__in=codes).values_list(
            "hs_code", "name_ko_official", "name_en_official"
        )
    }
    categories = {
        item.hs_code: item
        for item in HsCategory.objects.filter(hs_code__in=codes)
    }
    items = []
    for code in codes:
        if code not in rows:
            continue
        category = categories.get(code)
        items.append(
            {
                "hs_code": code,
                "name_ko_official": rows[code][0],
                "name_en_official": rows[code][1],
                "chapter_2": category.chapter_2 if category else "",
                "heading_4": category.heading_4 if category else "",
                "subheading_6": category.subheading_6 if category else "",
            }
        )
    return items


def recommend_codes(description, material="", use="", *, user_id=None, embedder=None, rewriter=None, picker=None):
    if not settings.HS_AI_RECOMMEND_ENABLED:
        raise RecommendDisabled()
    text = " ".join(part.strip() for part in (description, material, use) if part and part.strip())
    started = time.perf_counter()
    found = collect_candidates(text, user_id=user_id, embedder=embedder, rewriter=rewriter)
    shortlist = found["codes"][:20]
    details = hydrate_codes(shortlist)
    if picker is not None:
        chosen = picker(details)
    else:
        prompt = (
            "你只能从候选编码里选择最多 3 个。不要发明候选以外的编码，不要判断税率或 FTA。\n"
            '只返回 JSON：{"items":[{"hs_code":"","reason":"引用官方名称的理由","missing_info":["还缺的信息"]}]}\n'
            f"商品描述：{text}\n候选：{json.dumps(details, ensure_ascii=False)}"
        )
        try:
            chosen = parse_recommendation(_generate(prompt), set(shortlist))
        except (GeminiNotConfiguredError, GeminiTranslateError, HsAiError) as exc:
            raise HsAiError(exc.reason if isinstance(exc, HsAiError) else "ai_unavailable") from exc
    by_code = {item["hs_code"]: item for item in details}
    items = []
    for item in chosen:
        official = by_code.get(item["hs_code"])
        if official is None:
            continue
        items.append({**official, "reason": item["reason"], "missing_info": item["missing_info"]})
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "hs ai recommend user_id=%s description_length=%s candidates=%s codes=%s elapsed_ms=%s",
        user_id,
        len(description or ""),
        len(shortlist),
        [item["hs_code"] for item in items],
        elapsed_ms,
    )
    result = {"items": items, "keywords": found["keywords"]}
    if not items:
        result["message"] = "没有可用的推荐，请补充材质或用途后再试"
    return result


def ai_availability():
    from apps.common.system_settings import aiConfig

    configured = bool(aiConfig().get("api_key"))
    try:
        status = vector_status()
    except Exception:
        logger.exception("hs vector status failed")
        status = {"ready": False, "reason": "vector_unavailable"}
    return {
        "ai_search_available": configured,
        "vector_ready": bool(status.get("ready")),
        "vector_reason": status.get("reason") or "",
        "ai_recommend_enabled": bool(settings.HS_AI_RECOMMEND_ENABLED and configured),
    }


def hit_stats(cases):
    """cases: [{expected, ranked}] ranked 为查询返回的编码列表。"""
    totals = {"count": len(cases), "top3_code": 0, "top10_code": 0, "top3_prefix": 0, "top10_prefix": 0}
    for case in cases:
        expected = case["expected"]
        ranked = case["ranked"]
        prefix = expected[:6]
        if any(code == expected for code in ranked[:3]):
            totals["top3_code"] += 1
        if any(code == expected for code in ranked[:10]):
            totals["top10_code"] += 1
        if any(code.startswith(prefix) for code in ranked[:3]):
            totals["top3_prefix"] += 1
        if any(code.startswith(prefix) for code in ranked[:10]):
            totals["top10_prefix"] += 1
    count = totals["count"] or 1
    totals["rates"] = {key: round(totals[key] / count, 4) for key in ("top3_code", "top10_code", "top3_prefix", "top10_prefix")}
    return totals
