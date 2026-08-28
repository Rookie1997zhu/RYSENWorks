from apps.common.signed_access import signPayload
from apps.orders.models import StageAttachment


def buildAttachmentSignedUrl(request, attachment: StageAttachment, purpose: str) -> str:
    token = signPayload(
        {
            "kind": "attachment",
            "attachment_id": attachment.id,
            "order_id": attachment.order_id,
            "stage": attachment.stage,
            "user_id": request.user.id,
            "purpose": purpose,
        }
    )
    base = request.build_absolute_uri(
        f"/api/orders/{attachment.order_id}/stages/{attachment.stage}/attachments/{attachment.id}/content/"
    )
    return f"{base}?token={token}&purpose={purpose}"


def buildFolderArchiveSignedUrl(request, order_id: int, stage: str, folder_id: int | None) -> str:
    token = signPayload(
        {
            "kind": "folder_archive",
            "order_id": order_id,
            "stage": stage,
            "folder_id": folder_id,
            "user_id": request.user.id,
        }
    )
    folder_part = "root" if folder_id is None else str(folder_id)
    base = request.build_absolute_uri(
        f"/api/orders/{order_id}/stages/{stage}/folders/{folder_part}/archive/"
    )
    return f"{base}?token={token}"
