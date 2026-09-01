from django.db import migrations


def seed_company_profile(apps, schema_editor):
    CompanyProfile = apps.get_model("logistics", "CompanyProfile")
    if CompanyProfile.objects.exists():
        return
    CompanyProfile.objects.create(
        name="DONGGUAN RYSEN ELECTRONIC TECHNOLOGY., LTD.",
        address=(
            "ROOM 803, 8TH FLOOR, NO. 3 LIANCHENG MINLIAN ROAD, "
            "QIAOTOU TOWN, DONGGUAN CITY, GUANGDONG PROVINCE, CHINA"
        ),
        contact="Huang jie cong",
        phone="TEL: +86-18823571164",
    )


def unseed_company_profile(apps, schema_editor):
    CompanyProfile = apps.get_model("logistics", "CompanyProfile")
    CompanyProfile.objects.filter(
        name="DONGGUAN RYSEN ELECTRONIC TECHNOLOGY., LTD."
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("logistics", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_company_profile, unseed_company_profile),
    ]
