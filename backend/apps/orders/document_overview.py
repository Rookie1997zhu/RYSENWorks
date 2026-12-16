"""One-glance status of an order's Ordersheet / PI / BOM / shipment."""
from decimal import Decimal

from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.boms.models import Bom, BomItem
from apps.common.permission_registry import userHasPermission
from apps.common.response import ok
from apps.logistics.models import Shipment
from apps.orders.access import getOrderForUser
from apps.ordersheets.models import Ordersheet
from apps.ordersheets.prefill import PREFILL_SOURCES, sourceDocument
from apps.proformas.models import ProformaInvoice

# 顺序即页面上的展示顺序；permission 前缀对应 xxx.view / xxx.create
DOCUMENTS = (
    ("ordersheet", "ordersheet", Ordersheet),
    ("proforma", "pi", ProformaInvoice),
    ("bom", "bom", Bom),
    ("shipment", "shipment", Shipment),
)


def _number(kind: str, doc) -> str:
    text = {"proforma": "pi_no", "bom": "version", "shipment": "invoice_no"}.get(kind)
    return (getattr(doc, text, "") if text else "") or f"#{doc.id}"


def _summary(kind: str, doc) -> dict:
    items = list(doc.items.all())
    materials = None
    if kind == "bom":
        # BOM 的数量指成品行；物料明细只报行数
        materials = sum(1 for item in items if item.row_type == BomItem.RowType.ITEM)
        items = [item for item in items if item.row_type == BomItem.RowType.PRODUCT]
    spare = None
    if kind == "ordersheet":
        spare = str(sum((item.spare_quantity or Decimal("0") for item in items), Decimal("0")))
    return {
        "id": doc.id,
        "number": _number(kind, doc),
        "status": getattr(doc, "status", ""),
        "generation_status": doc.generation_status,
        "item_count": len(items),
        "material_count": materials,
        "quantity": str(sum((item.quantity or Decimal("0") for item in items), Decimal("0"))),
        "spare_quantity": spare,
        "updated_at": doc.updated_at,
    }


def _source(order, kind: str) -> dict | None:
    doc = sourceDocument(order, kind)
    if doc is None:
        return None
    return {
        "kind": kind,
        "number": _number(kind, doc),
        "status": doc.status,
        "item_count": len(doc.items.all()),
    }


def buildDocumentsOverview(order, user) -> list[dict]:
    """Only documents the user may view; sources only when the user may create."""
    sources: dict[str, dict | None] = {}
    rows = []
    for kind, permission, model in DOCUMENTS:
        if not userHasPermission(user, f"{permission}.view"):
            continue
        docs = model.objects.filter(order=order)
        # 沿用模型默认排序，第一张就是各单据面板默认选中的那张
        documents = [_summary(kind, doc) for doc in docs.prefetch_related("items")]
        available = []
        if userHasPermission(user, f"{permission}.create"):
            for name in PREFILL_SOURCES[kind]:
                if name not in sources:
                    sources[name] = _source(order, name)
                if sources[name]:
                    available.append(sources[name])
            # 已确认的来源优先；同状态保持推荐顺序
            available.sort(key=lambda source: source["status"] != "confirmed")
        rows.append(
            {
                "kind": kind,
                "count": len(documents),
                "latest": documents[0] if documents else None,
                "documents": documents,
                "sources": available,
            }
        )
    return rows


class OrderDocumentsOverviewView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        return ok(buildDocumentsOverview(order, request.user), request=request)
