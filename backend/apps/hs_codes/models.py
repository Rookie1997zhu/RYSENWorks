from django.db import models


class HsCode(models.Model):
    hs_code = models.CharField(max_length=10, primary_key=True)
    name_ko_official = models.TextField(blank=True, default="")
    name_en_official = models.TextField(blank=True, default="")
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    quantity_unit = models.CharField(max_length=16, blank=True, default="")
    weight_unit = models.CharField(max_length=16, blank=True, default="")
    description = models.TextField(blank=True, default="")
    source_file = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["hs_code"]

    def __str__(self):
        return self.hs_code


class HsProductName(models.Model):
    hs_code = models.CharField(max_length=10)
    name_id = models.CharField(max_length=8)
    name_ko_official = models.TextField(blank=True, default="")
    name_en_official = models.TextField(blank=True, default="")
    spec_ko = models.TextField(blank=True, default="")
    spec_en = models.TextField(blank=True, default="")
    spec_value = models.CharField(max_length=32, blank=True, default="")
    detail = models.TextField(blank=True, default="")
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    purpose_type = models.CharField(max_length=32, blank=True, default="")
    in_hs_master = models.CharField(max_length=8, blank=True, default="")
    source_file = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["hs_code", "name_id", "id"]
        indexes = [
            models.Index(fields=["hs_code"], name="hs_name_code"),
        ]


class HsCategory(models.Model):
    hs_code = models.CharField(max_length=10, unique=True)
    chapter_2 = models.TextField(blank=True, default="")
    heading_4 = models.TextField(blank=True, default="")
    subheading_6 = models.TextField(blank=True, default="")
    item_10 = models.TextField(blank=True, default="")
    nature_major_code = models.CharField(max_length=16, blank=True, default="")
    nature_major_name = models.TextField(blank=True, default="")
    nature_mid_code = models.CharField(max_length=16, blank=True, default="")
    nature_mid_name = models.TextField(blank=True, default="")
    nature_minor_code = models.CharField(max_length=16, blank=True, default="")
    nature_minor_name = models.TextField(blank=True, default="")
    in_hs_master = models.CharField(max_length=8, blank=True, default="")
    source_file = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["hs_code"]


class HsTariff(models.Model):
    hs_code = models.CharField(max_length=10)
    tariff_type = models.CharField(max_length=16, blank=True, default="")
    rate_raw = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    amount_per_unit = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    base_price = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    country_scope_code = models.CharField(max_length=8, blank=True, default="")
    purpose_rate_code = models.CharField(max_length=8, blank=True, default="")
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    in_hs_master = models.CharField(max_length=8, blank=True, default="")
    source_file = models.CharField(max_length=255, blank=True, default="")
    agreement_name = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["hs_code", "tariff_type", "id"]
        indexes = [
            models.Index(fields=["hs_code", "effective_from", "effective_to"], name="hs_tariff_code_dates"),
        ]


class HsImportMeta(models.Model):
    dataset = models.CharField(max_length=32)
    source_filename = models.CharField(max_length=255, blank=True, default="")
    source_sheet = models.CharField(max_length=64, blank=True, default="")
    rows_exported = models.PositiveIntegerField(default=0)
    official_data_date = models.CharField(max_length=32, blank=True, default="")
    note = models.TextField(blank=True, default="")
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["dataset"]
