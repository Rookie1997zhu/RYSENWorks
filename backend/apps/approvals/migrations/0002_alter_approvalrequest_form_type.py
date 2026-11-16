from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("approvals", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="approvalrequest",
            name="form_type",
            field=models.CharField(
                choices=[
                    ("leave", "休假申请书"),
                    ("sick_leave", "病假申请书"),
                    ("incident", "情况说明书"),
                    ("expense", "费用支出审批单"),
                    ("proposal", "禀议书"),
                    ("supply_purchase", "内部采购申请"),
                ],
                max_length=20,
            ),
        ),
    ]
