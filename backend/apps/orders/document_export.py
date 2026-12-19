"""Render an order document on demand: Excel to download, PDF to preview. Nothing is stored."""
import os
import tempfile
from io import BytesIO

from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.boms.document_builder import renderBomWorkbook
from apps.common.gotenberg_convert import convert_to_pdf
from apps.common.permission_registry import userHasPermission
from apps.common.response import fail
from apps.logistics.document_builder import renderShipmentWorkbooks
from apps.orders.access import getOrderForUser
from apps.orders.document_overview import DOCUMENTS
from apps.ordersheets.document_builder import renderOrdersheetWorkbook
from apps.proformas.document_builder import renderProformaWorkbook

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
RENDERERS = {
    "ordersheet": renderOrdersheetWorkbook,
    "proforma": renderProformaWorkbook,
    "bom": renderBomWorkbook,
    "shipment": lambda shipment: renderShipmentWorkbooks(shipment)[0],
}


def _pdfBytes(filename: str, content: bytes) -> bytes | None:
    handle, path = tempfile.mkstemp(suffix=".xlsx")
    try:
        with os.fdopen(handle, "wb") as temp:
            temp.write(content)
        return convert_to_pdf(path, filename)
    finally:
        os.unlink(path)


class OrderDocumentExportView(APIView):
    """`?as=pdf` returns a preview; otherwise the Excel file."""

    permission_classes = [IsAuthenticated]

    def get(self, request, order_id, kind, document_id):
        match = next((row for row in DOCUMENTS if row[0] == kind), None)
        if match is None:
            raise NotFound()
        _, permission, model = match
        if not userHasPermission(request.user, f"{permission}.view"):
            raise PermissionDenied()
        order = getOrderForUser(request.user, order_id)
        document = get_object_or_404(model, pk=document_id, order=order)
        if not document.items.exists():
            return fail("DOCUMENT_NO_ITEMS", "请先录入明细", request=request, status=400)

        filename, content = RENDERERS[kind](document)
        if request.query_params.get("as") != "pdf":
            return FileResponse(
                BytesIO(content), as_attachment=True, filename=filename, content_type=XLSX_TYPE
            )
        pdf = _pdfBytes(filename, content)
        if not pdf:
            return fail(
                "DOCUMENT_PREVIEW_FAILED", "预览生成失败，请改用导出", request=request, status=502
            )
        return FileResponse(
            BytesIO(pdf),
            filename=f"{os.path.splitext(filename)[0]}.pdf",
            content_type="application/pdf",
        )
