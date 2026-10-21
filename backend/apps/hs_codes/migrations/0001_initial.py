from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="HsCode",
            fields=[
                ("hs_code", models.CharField(max_length=10, primary_key=True, serialize=False)),
                ("name_ko_official", models.TextField(blank=True, default="")),
                ("name_en_official", models.TextField(blank=True, default="")),
                ("effective_from", models.DateField(blank=True, null=True)),
                ("effective_to", models.DateField(blank=True, null=True)),
                ("quantity_unit", models.CharField(blank=True, default="", max_length=16)),
                ("weight_unit", models.CharField(blank=True, default="", max_length=16)),
                ("description", models.TextField(blank=True, default="")),
                ("source_file", models.CharField(blank=True, default="", max_length=255)),
            ],
            options={"ordering": ["hs_code"]},
        ),
        migrations.CreateModel(
            name="HsProductName",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("hs_code", models.CharField(max_length=10)),
                ("name_id", models.CharField(max_length=8)),
                ("name_ko_official", models.TextField(blank=True, default="")),
                ("name_en_official", models.TextField(blank=True, default="")),
                ("spec_ko", models.TextField(blank=True, default="")),
                ("spec_en", models.TextField(blank=True, default="")),
                ("spec_value", models.CharField(blank=True, default="", max_length=32)),
                ("detail", models.TextField(blank=True, default="")),
                ("valid_from", models.DateField(blank=True, null=True)),
                ("valid_to", models.DateField(blank=True, null=True)),
                ("purpose_type", models.CharField(blank=True, default="", max_length=32)),
                ("in_hs_master", models.CharField(blank=True, default="", max_length=8)),
                ("source_file", models.CharField(blank=True, default="", max_length=255)),
            ],
            options={"ordering": ["hs_code", "name_id"]},
        ),
        migrations.CreateModel(
            name="HsCategory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("hs_code", models.CharField(max_length=10, unique=True)),
                ("chapter_2", models.TextField(blank=True, default="")),
                ("heading_4", models.TextField(blank=True, default="")),
                ("subheading_6", models.TextField(blank=True, default="")),
                ("item_10", models.TextField(blank=True, default="")),
                ("nature_major_code", models.CharField(blank=True, default="", max_length=16)),
                ("nature_major_name", models.TextField(blank=True, default="")),
                ("nature_mid_code", models.CharField(blank=True, default="", max_length=16)),
                ("nature_mid_name", models.TextField(blank=True, default="")),
                ("nature_minor_code", models.CharField(blank=True, default="", max_length=16)),
                ("nature_minor_name", models.TextField(blank=True, default="")),
                ("in_hs_master", models.CharField(blank=True, default="", max_length=8)),
                ("source_file", models.CharField(blank=True, default="", max_length=255)),
            ],
            options={"ordering": ["hs_code"]},
        ),
        migrations.CreateModel(
            name="HsTariff",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("hs_code", models.CharField(max_length=10)),
                ("tariff_type", models.CharField(blank=True, default="", max_length=16)),
                ("rate_raw", models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True)),
                ("amount_per_unit", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                ("base_price", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                ("country_scope_code", models.CharField(blank=True, default="", max_length=8)),
                ("purpose_rate_code", models.CharField(blank=True, default="", max_length=8)),
                ("effective_from", models.DateField(blank=True, null=True)),
                ("effective_to", models.DateField(blank=True, null=True)),
                ("in_hs_master", models.CharField(blank=True, default="", max_length=8)),
                ("source_file", models.CharField(blank=True, default="", max_length=255)),
            ],
            options={"ordering": ["hs_code", "tariff_type", "id"]},
        ),
        migrations.CreateModel(
            name="HsImportMeta",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("dataset", models.CharField(max_length=32)),
                ("source_filename", models.CharField(blank=True, default="", max_length=255)),
                ("source_sheet", models.CharField(blank=True, default="", max_length=64)),
                ("rows_exported", models.PositiveIntegerField(default=0)),
                ("official_data_date", models.CharField(blank=True, default="", max_length=32)),
                ("note", models.TextField(blank=True, default="")),
                ("imported_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["dataset"]},
        ),
        migrations.AddConstraint(
            model_name="hsproductname",
            constraint=models.UniqueConstraint(fields=("hs_code", "name_id"), name="hs_name_code_id"),
        ),
        migrations.AddIndex(
            model_name="hsproductname",
            index=models.Index(fields=["hs_code"], name="hs_name_code"),
        ),
        migrations.AddIndex(
            model_name="hstariff",
            index=models.Index(fields=["hs_code", "effective_from", "effective_to"], name="hs_tariff_code_dates"),
        ),
    ]
