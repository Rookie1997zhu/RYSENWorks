from django.db import models


def formatBilingualLabel(nameEn, nameKo, fallback=""):
    en = (nameEn or "").strip()
    ko = (nameKo or "").strip()
    if en and ko:
        return f"{en} ({ko})"
    return en or ko or (fallback or "").strip()


class Customer(models.Model):
    name = models.CharField(max_length=200, unique=True)
    name_ko = models.CharField(max_length=200, blank=True, default="")
    name_en = models.CharField(max_length=200, blank=True, default="")
    address = models.CharField(max_length=500, blank=True, default="")
    address_en = models.CharField(max_length=500, blank=True, default="")
    address_ko = models.CharField(max_length=500, blank=True, default="")
    postal_code = models.CharField(max_length=20, blank=True, default="")
    contact = models.CharField(max_length=100, blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def display_name(self):
        ko = (self.name_ko or "").strip()
        en = (self.name_en or "").strip()
        if ko and en:
            return f"{en} / {ko}"
        return en or ko or self.name

    @property
    def consignee_name(self):
        return formatBilingualLabel(self.name_en, self.name_ko, self.name)


class EndCustomer(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="end_customers")
    name = models.CharField(max_length=200)
    name_ko = models.CharField(max_length=200, blank=True, default="")
    name_en = models.CharField(max_length=200, blank=True, default="")
    address = models.CharField(max_length=500, blank=True, default="")
    address_en = models.CharField(max_length=500, blank=True, default="")
    address_ko = models.CharField(max_length=500, blank=True, default="")
    postal_code = models.CharField(max_length=20, blank=True, default="")
    contact = models.CharField(max_length=100, blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "name"],
                name="uniq_end_customer_per_customer",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def display_name(self):
        ko = (self.name_ko or "").strip()
        en = (self.name_en or "").strip()
        if ko and en:
            return f"{en} / {ko}"
        return en or ko or self.name

    @property
    def consignee_name(self):
        return formatBilingualLabel(self.name_en, self.name_ko, self.name)


class Product(models.Model):
    code = models.CharField(max_length=64, db_index=True)
    name = models.CharField(max_length=200)
    unit = models.CharField(max_length=20, default="件")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"
