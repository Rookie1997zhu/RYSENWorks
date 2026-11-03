"""Stage D: AI suggest KRW from historical quotes + formula."""

from __future__ import annotations

import json
import logging
import statistics
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Callable

from django.conf import settings
from django.utils import timezone

from apps.archive.models import HistoricalQuote
from apps.common.gemini_translate import (
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiTranslateError,
)
from apps.pricing.models import QuoteDraft
from apps.pricing.recall import desensitizeCandidate, recallDiagnostics, recallHistoricalQuotes
from apps.pricing.services import FormulaResult, PricingError, calculateFormula

logger = logging.getLogger(__name__)

TWOPLACES = Decimal("0.01")
GenerateFn = Callable[[str], str]


@dataclass
class SuggestResult:
    formula: dict | None
    formula_result: FormulaResult | None
    ai: dict
    candidates_brief: list[dict]


def _quantizeMoney(value: Decimal) -> Decimal:
    return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def _toDecimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _krwCandidates(candidates_brief: list[dict]) -> list[Decimal]:
    prices = []
    for item in candidates_brief:
        if item.get("currency") != HistoricalQuote.Currency.KRW:
            continue
        price = _toDecimal(item.get("unit_price"))
        if price is not None and price > 0:
            prices.append(price)
    return prices


def _fallbackSuggest(candidates_brief: list[dict], formula_krw: Decimal | None) -> dict:
    prices = _krwCandidates(candidates_brief)
    if prices:
        suggested = _quantizeMoney(Decimal(str(statistics.median(prices))))
        confidence = "medium" if len(prices) >= 3 else "low"
        rationale = f"Gemini 不可用，已按规则排序候选的 KRW 中位价参考（n={len(prices)}）。"
        selected = [
            item["id"]
            for item in candidates_brief
            if item.get("currency") == HistoricalQuote.Currency.KRW
            and _toDecimal(item.get("unit_price")) is not None
        ][:5]
    elif formula_krw is not None:
        suggested = _quantizeMoney(formula_krw)
        confidence = "low"
        rationale = "Gemini 不可用且无 KRW 历史单价，暂以公式价作为参考。"
        selected = []
    else:
        return {
            "ai_status": QuoteDraft.AiStatus.BLOCKED,
            "ai_suggested_krw": None,
            "ai_confidence": "none",
            "ai_rationale": "无可用 KRW 历史单价，且公式价不可用。",
            "selected_quote_ids": [],
            "risks": ["no_krw_history", "gemini_unavailable"],
            "missing_info": ["historical_krw_unit_price"],
            "source": "fallback",
        }

    risks = ["gemini_unavailable"]
    if any(item.get("unreviewed_risk") for item in candidates_brief):
        risks.append("unreviewed_pending_candidates")
    if any(item.get("cross_customer") for item in candidates_brief):
        risks.append("cross_customer_candidates")

    return {
        "ai_status": QuoteDraft.AiStatus.UNAVAILABLE,
        "ai_suggested_krw": suggested,
        "ai_confidence": confidence,
        "ai_rationale": rationale,
        "selected_quote_ids": selected,
        "risks": risks,
        "missing_info": [],
        "source": "fallback",
    }


def _defaultGenerate(prompt: str) -> str:
    from apps.common.gemini_translate import configuredGeminiModel
    from apps.common.system_settings import aiConfig

    config = aiConfig()
    if not config["api_key"]:
        raise GeminiNotConfiguredError("Gemini API key not configured")
    model = configuredGeminiModel(config)
    request_options = {"timeout": getattr(settings, "GEMINI_TRANSLATE_TIMEOUT", 30)}
    try:
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"},
            request_options=request_options,
        )
    except Exception:
        logger.info("pricing ai json mode unavailable, retry plain text")
        response = model.generate_content(prompt, request_options=request_options)
    return getattr(response, "text", "") or ""


def _parseAiJson(raw: str) -> dict:
    text = (raw or "").strip()
    if not text:
        raise ValueError("empty ai response")
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("ai response is not object")
    return data


def _geminiSuggest(
    *,
    inquiry: dict,
    candidates_brief: list[dict],
    formula_krw: Decimal | None,
    markup_rate: Decimal | None,
    fx_rate: Decimal | None,
    generate: GenerateFn,
) -> dict:
    prompt = (
        "你是韩币报价顾问。根据询价与脱敏历史报价候选，挑选最相关记录并给出 KRW 建议单价。\n"
        "只返回 JSON，不要解释。不得修改加成规则或汇率；不得编造候选中不存在的报价 id。\n"
        "格式："
        '{"suggested_krw":number,"confidence":"high|medium|low","selected_quote_ids":[int],'
        '"rationale":"string","risks":["string"],"missing_info":["string"]}\n'
        "若规格明显无法匹配或信息不足，suggested_krw 可为 null，confidence=low，并在 risks 写 blocked_reason。\n"
        f"询价：{json.dumps(inquiry, ensure_ascii=False)}\n"
        f"markup_rate：{json.dumps(str(markup_rate) if markup_rate is not None else None, ensure_ascii=False)}\n"
        f"fx_rate_cny_krw：{json.dumps(str(fx_rate) if fx_rate is not None else None, ensure_ascii=False)}\n"
        f"formula_krw：{json.dumps(str(formula_krw) if formula_krw is not None else None, ensure_ascii=False)}\n"
        f"候选：{json.dumps(candidates_brief, ensure_ascii=False)}\n"
    )
    parsed = _parseAiJson(generate(prompt))
    allowed_ids = {item["id"] for item in candidates_brief}
    selected = []
    for raw_id in parsed.get("selected_quote_ids") or []:
        try:
            qid = int(raw_id)
        except (TypeError, ValueError):
            continue
        if qid in allowed_ids and qid not in selected:
            selected.append(qid)

    suggested = _toDecimal(parsed.get("suggested_krw"))
    confidence = str(parsed.get("confidence") or "low").lower()
    if confidence not in {"high", "medium", "low"}:
        confidence = "low"
    rationale = str(parsed.get("rationale") or "").strip()
    risks = [str(r).strip() for r in (parsed.get("risks") or []) if str(r).strip()][:10]
    missing = [str(m).strip() for m in (parsed.get("missing_info") or []) if str(m).strip()][:10]

    if suggested is None or suggested <= 0:
        return {
            "ai_status": QuoteDraft.AiStatus.BLOCKED,
            "ai_suggested_krw": None,
            "ai_confidence": confidence,
            "ai_rationale": rationale or "模型判定信息不足，未产出确定建议价。",
            "selected_quote_ids": selected,
            "risks": risks or ["model_blocked"],
            "missing_info": missing,
            "source": "gemini",
        }

    if any(item.get("unreviewed_risk") for item in candidates_brief if item["id"] in selected):
        if "unreviewed_pending_candidates" not in risks:
            risks.append("unreviewed_pending_candidates")
    if any(item.get("cross_customer") for item in candidates_brief if item["id"] in selected):
        if "cross_customer_candidates" not in risks:
            risks.append("cross_customer_candidates")

    return {
        "ai_status": QuoteDraft.AiStatus.OK,
        "ai_suggested_krw": _quantizeMoney(suggested),
        "ai_confidence": confidence,
        "ai_rationale": rationale or "基于历史候选综合生成建议价。",
        "selected_quote_ids": selected,
        "risks": risks,
        "missing_info": missing,
        "source": "gemini",
    }


def suggestQuoteDraft(
    *,
    product_name: str = "",
    spec_summary: str = "",
    qty: Decimal | None = None,
    category: str,
    customer_id: int | None = None,
    cost_cny: Decimal,
    fx_snapshot_id: int | None = None,
    operator_id: int | None = None,
    generate: GenerateFn | None = None,
) -> SuggestResult:
    recalled = recallHistoricalQuotes(
        product_name=product_name,
        spec_summary=spec_summary,
        qty=qty,
        customer_id=customer_id,
    )
    candidates_brief = [desensitizeCandidate(item) for item in recalled]

    formula_result: FormulaResult | None = None
    formula_error: dict | None = None
    try:
        formula_result = calculateFormula(
            cost_cny=cost_cny,
            category=category,
            customer_id=customer_id,
            fx_snapshot_id=fx_snapshot_id,
        )
    except PricingError as exc:
        formula_error = {"code": exc.code, "message": exc.message, "details": exc.details}

    formula_payload = formula_result.calc_payload if formula_result else None
    formula_krw = formula_result.formula_krw if formula_result else None
    markup_rate = formula_result.markup_rate if formula_result else None
    fx_rate = formula_result.fx_rate_cny_krw if formula_result else None

    diagnostics = recallDiagnostics(
        product_name=product_name,
        spec_summary=spec_summary,
        qty=qty,
        customer_id=customer_id,
    )

    if not candidates_brief:
        ai = {
            "ai_status": QuoteDraft.AiStatus.BLOCKED,
            "ai_suggested_krw": None,
            "ai_confidence": "none",
            "ai_rationale": (
                "无合格历史报价候选（须 medium/high + 有效单价/币种/品名；"
                f"原因: {', '.join(diagnostics.get('reasons') or ['none'])}）。"
            ),
            "selected_quote_ids": [],
            "risks": ["no_candidates"],
            "missing_info": ["historical_quotes"],
            "source": "recall",
            "code": "PRICING_AI_NO_CANDIDATES",
        }
    else:
        inquiry = {
            "product_name": product_name or "",
            "spec_summary": spec_summary or "",
            "qty": str(qty) if qty is not None else None,
            "category": category,
            "cost_cny": str(cost_cny),
            "customer_id": customer_id,
        }
        try:
            ai = _geminiSuggest(
                inquiry=inquiry,
                candidates_brief=candidates_brief,
                formula_krw=formula_krw,
                markup_rate=markup_rate,
                fx_rate=fx_rate,
                generate=generate or _defaultGenerate,
            )
        except (GeminiNotConfiguredError, GeminiRateLimitError, GeminiTranslateError, ValueError, json.JSONDecodeError) as exc:
            logger.info("pricing ai fallback: %s", exc)
            ai = _fallbackSuggest(candidates_brief, formula_krw)
        except Exception as exc:
            logger.warning("pricing ai unexpected failure: %s", exc)
            ai = _fallbackSuggest(candidates_brief, formula_krw)
            ai["risks"] = list(ai.get("risks") or []) + ["unexpected_error"]

    cross_customer = any(item.get("cross_customer") for item in candidates_brief)
    primary_id = None
    selected_ids = ai.get("selected_quote_ids") or []
    if selected_ids:
        primary_id = selected_ids[0]
    elif candidates_brief:
        primary_id = candidates_brief[0]["id"]

    payload = {
        "candidates": candidates_brief,
        "selected_quote_ids": selected_ids,
        "risks": ai.get("risks") or [],
        "missing_info": ai.get("missing_info") or [],
        "source": ai.get("source"),
        "cross_customer": cross_customer,
        "operator_id": operator_id,
        "generated_at": timezone.now().isoformat(),
        "formula_error": formula_error,
        "model": "gemini" if ai.get("source") == "gemini" else ai.get("source"),
        "desensitized": True,
        "diagnostics": diagnostics,
    }
    if ai.get("code"):
        payload["code"] = ai["code"]

    ai_out = {
        "ai_status": ai["ai_status"],
        "ai_suggested_krw": str(ai["ai_suggested_krw"]) if ai.get("ai_suggested_krw") is not None else None,
        "ai_confidence": ai.get("ai_confidence") or "none",
        "ai_rationale": ai.get("ai_rationale") or "",
        "ai_payload": payload,
        "primary_source_quote": primary_id,
        "code": ai.get("code"),
    }
    if ai["ai_status"] == QuoteDraft.AiStatus.BLOCKED and not ai.get("code"):
        ai_out["code"] = "PRICING_AI_BLOCKED"
    elif ai["ai_status"] == QuoteDraft.AiStatus.UNAVAILABLE:
        ai_out["code"] = "PRICING_AI_UNAVAILABLE"

    return SuggestResult(
        formula=formula_payload,
        formula_result=formula_result,
        ai=ai_out,
        candidates_brief=candidates_brief,
    )


def applyAiToDraft(draft: QuoteDraft, suggest: SuggestResult) -> QuoteDraft:
    ai = suggest.ai
    draft.ai_status = ai["ai_status"]
    draft.ai_confidence = ai.get("ai_confidence") or "none"
    draft.ai_rationale = ai.get("ai_rationale") or ""
    draft.ai_payload = ai.get("ai_payload") or {}
    suggested = ai.get("ai_suggested_krw")
    draft.ai_suggested_krw = _toDecimal(suggested) if suggested is not None else None
    draft.primary_source_quote_id = ai.get("primary_source_quote")
    draft.save(
        update_fields=[
            "ai_status",
            "ai_confidence",
            "ai_rationale",
            "ai_payload",
            "ai_suggested_krw",
            "primary_source_quote",
            "updated_at",
        ]
    )
    return draft
