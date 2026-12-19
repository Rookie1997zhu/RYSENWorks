from apps.audit.services import recordAuditChanges

AUDIT_PREFIX = "accounting"


def recordAccountingAudit(request, kind, instance, before: dict, after: dict, *, action, order=None):
    """会计记录的审计统一以 accounting_ 开头，Excel 导出时据此隐藏金额。"""
    return recordAuditChanges(
        request,
        instance,
        before,
        after,
        action=action,
        target_type=f"{AUDIT_PREFIX}_{kind}",
        target_label=order.order_no if order is not None else f"{kind}#{instance.pk}",
        order=order,
    )
