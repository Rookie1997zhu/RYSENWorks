from django.db import migrations


def foldPayments(apps, schema_editor):
    """逐笔收款并成订单上的已付总额、最近付款日；备注和凭证跟着挪过去。"""
    Payment = apps.get_model("accounting", "Payment")
    OrderLedger = apps.get_model("accounting", "OrderLedger")
    Attachment = apps.get_model("accounting", "AccountingAttachment")
    byOrder = {}
    for payment in Payment.objects.order_by("paid_on", "id"):
        byOrder.setdefault(payment.order_id, []).append(payment)
    for orderId, payments in byOrder.items():
        ledger, _ = OrderLedger.objects.get_or_create(order_id=orderId)
        ledger.paid_amount = sum(p.amount for p in payments)
        ledger.paid_on = payments[-1].paid_on
        ledger.note = "\n".join([text for text in [ledger.note, *(p.note for p in payments)] if text])
        ledger.save()
    # 先取出全部行再改，避免订单号与收款号撞车时改两遍
    orderOf = {p.id: p.order_id for p in Payment.objects.all()}
    for row in list(Attachment.objects.filter(owner_type="payment")):
        if row.owner_id in orderOf:
            row.owner_type, row.owner_id = "order", orderOf[row.owner_id]
            row.save(update_fields=["owner_type", "owner_id"])


class Migration(migrations.Migration):

    dependencies = [("accounting", "0002_ledger_paid_fields")]

    operations = [migrations.RunPython(foldPayments, migrations.RunPython.noop)]
