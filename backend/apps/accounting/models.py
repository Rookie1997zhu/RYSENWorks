from django.conf import settings
from django.db import models

MONEY = {"max_digits": 14, "decimal_places": 2}


def _userFk(related_name="+"):
    return models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name=related_name
    )


class OrderLedger(models.Model):
    """订单上只属于财务的信息。"""

    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="ledger")
    amount_override = models.DecimalField(null=True, blank=True, **MONEY)
    # 手填的出货日期；为空时取订单点“完成”的时间
    shipped_on = models.DateField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    settled = models.BooleanField(default=False)
    settled_at = models.DateTimeField(null=True, blank=True)
    settled_by = _userFk()


class Payment(models.Model):
    """客户分批付款，一批一条。"""

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    # 页面录入必填；早先只手填了累计金额、没填日期的记录转过来时为空
    paid_on = models.DateField(null=True, blank=True)
    amount = models.DecimalField(**MONEY)
    note = models.CharField(max_length=200, blank=True, default="")
    created_by = _userFk()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["paid_on", "id"]


class ShipmentRecord(models.Model):
    """页面已去掉出货列，表保留着，以后要恢复时数据还在。"""

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="shipment_records")
    shipped_on = models.DateField()
    quantity = models.PositiveIntegerField()

    class Meta:
        ordering = ["shipped_on", "id"]


class MonthlySales(models.Model):
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    sales_amount = models.DecimalField(default=0, **MONEY)
    sales_cost = models.DecimalField(default=0, **MONEY)
    note = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["year", "month"], name="acc_sales_year_month")]


class Expense(models.Model):
    class Category(models.TextChoices):
        RENT = "rent", "租金"
        SAMPLE = "sample", "样品费用"
        DEFECT = "defect", "不良替换费用"
        OTHER = "other", "其他运营费用"

    category = models.CharField(max_length=10, choices=Category.choices)
    spent_on = models.DateField()
    description = models.CharField(max_length=200)
    amount = models.DecimalField(**MONEY)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["spent_on", "id"]
        indexes = [models.Index(fields=["spent_on"], name="acc_expense_date")]


class Employee(models.Model):
    class Group(models.TextChoices):
        MANAGEMENT = "management", "管理人员"
        PRODUCTION = "production", "生产人员"

    name = models.CharField(max_length=100)
    group = models.CharField(max_length=12, choices=Group.choices)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["group", "name", "id"]


class MonthlyPay(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="pays")
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    amount = models.DecimalField(**MONEY)
    group = models.CharField(max_length=12, choices=Employee.Group.choices)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "year", "month"], name="acc_pay_month")]


class Attendance(models.Model):
    class Status(models.TextChoices):
        NORMAL = "normal", "正常"
        OVERTIME = "overtime", "加班"
        LEAVE = "leave", "请假"
        ABSENT = "absent", "缺勤"

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="attendance")
    work_date = models.DateField()
    clock_in = models.TimeField(null=True, blank=True)
    clock_out = models.TimeField(null=True, blank=True)
    break_minutes = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NORMAL)

    class Meta:
        ordering = ["work_date", "id"]
        constraints = [models.UniqueConstraint(fields=["employee", "work_date"], name="acc_attendance_day")]


class AccountingAttachment(models.Model):
    class Owner(models.TextChoices):
        ORDER = "order", "收款凭证"
        PAYMENT = "payment", "付款凭证"
        SALES = "sales", "销售与成本"
        EXPENSE = "expense", "费用"
        PAY = "pay", "工资"

    owner_type = models.CharField(max_length=10, choices=Owner.choices)
    owner_id = models.PositiveBigIntegerField()
    file = models.FileField(upload_to="accounting/%Y/%m/")
    original_name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField(default=0)
    uploaded_by = _userFk()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["owner_type", "owner_id"], name="acc_attach_owner")]
