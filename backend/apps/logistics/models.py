from decimal import Decimal

from django.conf import settings
from django.db import models


class CompanyProfile(models.Model):
    """Singleton shipper header used on Invoice / Packing List."""

    name = models.CharField(max_length=300)
    address = models.CharField(max_length=500, blank=True, default="")
    contact = models.CharField(max_length=100, blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Company profile"

    def __str__(self):
        return self.name

    @classmethod
    def getSolo(cls):
        obj = cls.objects.first()
        if obj:
            return obj
        return cls.objects.create(
            name="DONGGUAN RYSEN ELECTRONIC TECHNOLOGY., LTD.",
            address=(
                "ROOM 803, 8TH FLOOR, NO. 3 LIANCHENG MINLIAN ROAD, "
                "QIAOTOU TOWN, DONGGUAN CITY, GUANGDONG PROVINCE, CHINA"
            ),
            contact="Huang jie cong",
            phone="TEL: +86-18823571164",
        )


class FreightRate(models.Model):
    class TransportMode(models.TextChoices):
        AIR = "air", "空运"

    class PaymentType(models.TextChoices):
        COLLECT = "collect", "到付"
        PREPAID = "prepaid", "预付"

    class Currency(models.TextChoices):
        KRW = "KRW", "KRW"
        CNY = "CNY", "CNY"

    transport_mode = models.CharField(
        max_length=10, choices=TransportMode.choices, default=TransportMode.AIR
    )
    payment_type = models.CharField(max_length=10, choices=PaymentType.choices)
    weight_from = models.DecimalField(max_digits=8, decimal_places=2)
    weight_to = models.DecimalField(max_digits=8, decimal_places=2)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, choices=Currency.choices)

    class Meta:
        ordering = ["transport_mode", "payment_type", "weight_to"]
        indexes = [
            models.Index(
                fields=["transport_mode", "payment_type", "weight_to"],
                name="logistics_rate_lookup",
            ),
        ]

    def __str__(self):
        return f"{self.transport_mode}/{self.payment_type} {self.weight_from}-{self.weight_to}={self.amount}{self.currency}"


class Shipment(models.Model):
    class TransportMode(models.TextChoices):
        AIR = "air", "空运"
        SEA = "sea", "海运"

    class PaymentType(models.TextChoices):
        COLLECT = "collect", "到付"
        PREPAID = "prepaid", "预付"

    class FreightBasis(models.TextChoices):
        ACTUAL = "actual", "实重"
        VOLUME = "volume", "体积重"

    class GenerationStatus(models.TextChoices):
        IDLE = "idle", "未生成"
        PENDING = "pending", "排队中"
        PROCESSING = "processing", "生成中"
        DONE = "done", "已完成"
        FAILED = "failed", "失败"

    order = models.ForeignKey(
        "orders.Order", on_delete=models.CASCADE, related_name="shipments"
    )
    transport_mode = models.CharField(
        max_length=10, choices=TransportMode.choices, default=TransportMode.AIR
    )
    payment_type = models.CharField(
        max_length=10,
        choices=PaymentType.choices,
        blank=True,
        default=PaymentType.COLLECT,
    )

    invoice_no = models.CharField(max_length=100, blank=True, default="")
    invoice_date = models.DateField(null=True, blank=True)
    payment_terms = models.CharField(max_length=50, blank=True, default="T/T")
    delivery_terms = models.CharField(max_length=50, blank=True, default="EX-Work")
    port_of_loading = models.CharField(max_length=100, blank=True, default="SHEKOU,CHINA")
    final_destination = models.CharField(
        max_length=100, blank=True, default="INCHEON KOREA"
    )
    carrier = models.CharField(max_length=100, blank=True, default="")
    vessel = models.CharField(max_length=100, blank=True, default="")
    on_board_date = models.DateField(null=True, blank=True)
    bl_no = models.CharField(max_length=100, blank=True, default="")
    lc_no = models.CharField(max_length=100, blank=True, default="N/A")
    remarks = models.TextField(blank=True, default="")
    other_references = models.CharField(max_length=100, blank=True, default="FTA CO")

    # Consignee snapshot (do not write back to customer master)
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="shipments",
    )
    end_customer = models.ForeignKey(
        "catalog.EndCustomer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="shipments",
    )
    consignee_name = models.CharField(max_length=200, blank=True, default="")
    consignee_address = models.CharField(max_length=500, blank=True, default="")
    consignee_address_ko = models.CharField(max_length=500, blank=True, default="")
    consignee_contact = models.CharField(max_length=100, blank=True, default="")
    consignee_phone = models.CharField(max_length=50, blank=True, default="")
    consignee_fax = models.CharField(max_length=50, blank=True, default="")
    consignee_postal_code = models.CharField(max_length=20, blank=True, default="")

    # Freight results (air only)
    actual_weight = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    volume_weight = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    chargeable_weight = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    freight_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    freight_currency = models.CharField(max_length=3, blank=True, default="")
    freight_basis = models.CharField(
        max_length=10, choices=FreightBasis.choices, blank=True, default=""
    )

    pre_pack_photo = models.ForeignKey(
        "ShipmentPhoto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    small_pack_photo = models.ForeignKey(
        "ShipmentPhoto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    large_pack_photo = models.ForeignKey(
        "ShipmentPhoto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    generation_status = models.CharField(
        max_length=20,
        choices=GenerationStatus.choices,
        default=GenerationStatus.IDLE,
    )
    generation_error = models.CharField(max_length=500, blank=True, default="")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_shipments",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Shipment#{self.pk} order={self.order_id} {self.transport_mode}"


class ShipmentPhoto(models.Model):
    shipment = models.ForeignKey(
        Shipment, on_delete=models.CASCADE, related_name="photos"
    )
    file = models.ImageField(upload_to="shipment_photos/%Y/%m/")
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"ShipmentPhoto#{self.pk} shipment={self.shipment_id}"


class ShipmentItem(models.Model):
    shipment = models.ForeignKey(
        Shipment, on_delete=models.CASCADE, related_name="items"
    )
    line_no = models.PositiveIntegerField(default=1)
    shipping_mark = models.CharField(max_length=200, blank=True, default="")
    pallet_no = models.CharField(max_length=100, blank=True, default="")
    description = models.CharField(max_length=300, blank=True, default="")
    name_cn = models.CharField(max_length=200, blank=True, default="")
    material = models.CharField(max_length=100, blank=True, default="")
    brand = models.CharField(max_length=100, blank=True, default="")
    art_no = models.CharField(max_length=100, blank=True, default="")
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    qty_per_carton = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    cartons = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    gross_per_carton = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True
    )
    gross_weight = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True
    )
    net_per_carton = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True
    )
    net_weight = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True
    )
    length_cm = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    width_cm = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    height_cm = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    cbm_per_carton = models.DecimalField(
        max_digits=12, decimal_places=6, null=True, blank=True
    )
    cbm = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    hs_code = models.CharField(max_length=50, blank=True, default="")
    product_use = models.CharField(max_length=200, blank=True, default="")
    product_photo = models.ForeignKey(
        "ShipmentPhoto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    inbox_photo = models.ForeignKey(
        "ShipmentPhoto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    unit_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    amount = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )

    class Meta:
        ordering = ["line_no", "id"]

    def __str__(self):
        return f"Item#{self.line_no} {self.description}"
