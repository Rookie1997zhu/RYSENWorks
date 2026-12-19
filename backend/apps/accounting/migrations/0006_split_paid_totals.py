from django.db import migrations


def splitPaidTotals(apps, schema_editor):
    """订单上手填的累计已付金额，转成第一笔付款记录。"""
    OrderLedger = apps.get_model("accounting", "OrderLedger")
    Payment = apps.get_model("accounting", "Payment")
    Payment.objects.bulk_create(
        Payment(order_id=row.order_id, amount=row.paid_amount, paid_on=row.paid_on)
        for row in OrderLedger.objects.filter(paid_amount__gt=0).order_by("order_id")
    )


class Migration(migrations.Migration):

    dependencies = [("accounting", "0005_payment_and_shipped_on")]

    operations = [migrations.RunPython(splitPaidTotals, migrations.RunPython.noop)]
