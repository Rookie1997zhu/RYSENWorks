from django.db import migrations


def expensesToPayouts(apps, schema_editor):
    Expense = apps.get_model("accounting", "Expense")
    Payout = apps.get_model("accounting", "Payout")
    for expense in Expense.objects.all():
        expense.year, expense.month = expense.spent_on.year, expense.spent_on.month
        expense.save(update_fields=["year", "month"])
        Payout.objects.create(expense=expense, paid_on=expense.spent_on, amount=expense.amount, account="")


class Migration(migrations.Migration):

    dependencies = [("accounting", "0008_payables_schema")]

    operations = [migrations.RunPython(expensesToPayouts, migrations.RunPython.noop)]
