from datetime import date
from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("accounting", "0001_initial")]


class PaymentMigrationTests(TransactionTestCase):
    """付款记录经过几次结构调整，金额、日期、备注、凭证都不能丢。"""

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
        payment = new.get_model("accounting", "Payment").objects.get()
        self.assertEqual((payment.order_id, payment.amount, payment.paid_on), (order.id, Decimal("15.50"), date(2026, 5, 1)))
        self.assertEqual(ledger.note, "原备注\n定金")
        attachment = new.get_model("accounting", "AccountingAttachment").objects.get()
        self.assertEqual((attachment.owner_type, attachment.owner_id), ("order", order.id))

    def test_hand_filled_total_becomes_first_payment(self):
        old = self._migrate([("accounting", "0004_drop_payment")])
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        User = old.get_model("accounts", "User")
        Customer = old.get_model("catalog", "Customer")
        Order = old.get_model("orders", "Order")
        user = User.objects.create(username="m2_admin")
        customer = Customer.objects.create(name="M2")
        Ledger = old.get_model("accounting", "OrderLedger")
        ids = []
        for no, paid, paid_on in (("H-1", "80", date(2026, 6, 1)), ("H-2", "20", None), ("H-3", "0", None), ("H-4", None, None)):
            order = Order.objects.create(order_no=no, customer=customer, created_by=user, delivery_date=date(2027, 1, 1))
            Ledger.objects.create(order=order, paid_amount=None if paid is None else Decimal(paid), paid_on=paid_on)
            ids.append(order.id)

        new = self._migrate([node for node in leaves if node[0] == "accounting"])

        rows = new.get_model("accounting", "Payment").objects.order_by("order_id")
        self.assertEqual(
            [(p.order_id, p.amount, p.paid_on) for p in rows],
            [(ids[0], Decimal("80.00"), date(2026, 6, 1)), (ids[1], Decimal("20.00"), None)],
        )
