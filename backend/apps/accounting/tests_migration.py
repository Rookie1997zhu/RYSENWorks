from datetime import date
from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("accounting", "0001_initial")]


class PaymentMigrationTests(TransactionTestCase):
    """旧的逐笔收款并到订单上，金额、日期、备注、凭证都不能丢。"""

    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        executor.loader.build_graph()
        return executor.loader.project_state(targets).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_payments_fold_into_ledger(self):
        old = self._migrate(BEFORE)
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        User = old.get_model("accounts", "User")
        Customer = old.get_model("catalog", "Customer")
        Order = old.get_model("orders", "Order")
        user = User.objects.create(username="m_admin")
        order = Order.objects.create(order_no="MIG-1", customer=Customer.objects.create(name="M"), created_by=user,
                                     delivery_date=date(2027, 1, 1))
        old.get_model("accounting", "OrderLedger").objects.create(order=order, note="原备注")
        Payment = old.get_model("accounting", "Payment")
        first = Payment.objects.create(order=order, paid_on=date(2026, 4, 1), amount=Decimal("10"), note="定金")
        Payment.objects.create(order=order, paid_on=date(2026, 5, 1), amount=Decimal("5.50"))
        old.get_model("accounting", "AccountingAttachment").objects.create(
            owner_type="payment", owner_id=first.id, file="accounting/x.pdf", original_name="x.pdf"
        )

        new = self._migrate([node for node in leaves if node[0] == "accounting"])

        ledger = new.get_model("accounting", "OrderLedger").objects.get(order_id=order.id)
        self.assertEqual((ledger.paid_amount, ledger.paid_on), (Decimal("15.50"), date(2026, 5, 1)))
        self.assertEqual(ledger.note, "原备注\n定金")
        attachment = new.get_model("accounting", "AccountingAttachment").objects.get()
        self.assertEqual((attachment.owner_type, attachment.owner_id), ("order", order.id))
