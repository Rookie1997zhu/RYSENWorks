from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model

from apps.catalog.models import Product
from apps.inventory.models import StockItem

User = get_user_model()


class Command(BaseCommand):
    help = "Seed demo users, products and stock"

    def handle(self, *args, **options):
        demos = [
            ("admin", "admin123", "admin", "管理员"),
            ("purchase", "purchase123", "purchase", "采购员"),
            ("warehouse", "warehouse123", "warehouse", "仓管员"),
            ("production", "production123", "production", "生产员"),
        ]
        for username, password, role, name in demos:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"role": role, "first_name": name, "is_staff": role == "admin"},
            )
            user.role = role
            user.first_name = name
            user.is_staff = role == "admin"
            user.set_password(password)
            user.is_active = True
            user.save()
            self.stdout.write(f"{'created' if created else 'updated'} user {username}")

        # migrate legacy demo account if present
        legacy = User.objects.filter(username="staff").first()
        if legacy:
            legacy.role = "purchase"
            legacy.save(update_fields=["role"])

        products = [
            ("P-001", "标准零件A", "件"),
            ("P-002", "标准零件B", "件"),
            ("P-003", "包装材料", "箱"),
        ]
        for code, name, unit in products:
            product, _ = Product.objects.get_or_create(code=code, defaults={"name": name, "unit": unit})
            StockItem.objects.get_or_create(product=product, defaults={"quantity": 100})

        self.stdout.write(self.style.SUCCESS("seed done"))
