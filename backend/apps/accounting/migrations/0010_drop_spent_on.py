from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("accounting", "0009_payables_data")]

    # 注意：反向迁移在有数据的表上会失败（0009 的反向是 noop，spent_on 加回来后不能为空）。
    operations = [
        migrations.AlterField(model_name="expense", name="year", field=models.PositiveSmallIntegerField()),
        migrations.AlterField(model_name="expense", name="month", field=models.PositiveSmallIntegerField()),
        migrations.RemoveIndex(model_name="expense", name="acc_expense_date"),
        migrations.RemoveField(model_name="expense", name="spent_on"),
        migrations.AlterModelOptions(name="expense", options={"ordering": ["year", "month", "id"]}),
        migrations.AddIndex(
            model_name="expense", index=models.Index(fields=["year", "month"], name="acc_expense_month")
        ),
    ]
