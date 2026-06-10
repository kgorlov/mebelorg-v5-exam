from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
import shutil

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from store.models import (
    Category,
    Manufacturer,
    Order,
    OrderItem,
    OrderStatus,
    PickupPoint,
    Product,
    Supplier,
    Unit,
    UserAccount,
)
from store.xlsx_reader import read_first_sheet


ROLE_MAP = {
    'Администратор': UserAccount.ROLE_ADMIN,
    'Менеджер': UserAccount.ROLE_MANAGER,
    'Авторизированный клиент': UserAccount.ROLE_CLIENT,
}


class Command(BaseCommand):
    help = 'Loads V5 import spreadsheets into the application database.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--source',
            default=settings.BASE_DIR / 'data' / 'import',
            type=Path,
            help='Directory with V5 xlsx import files.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        self.source_dir = Path(options['source'])
        self.warnings = []

        self._clear_database()
        self._load_pickup_points()
        self._load_users()
        self._load_products()
        self._load_orders()
        self._write_warnings()

        self.stdout.write(self.style.SUCCESS('Import finished successfully.'))
        if self.warnings:
            self.stdout.write(self.style.WARNING(f'Warnings: {len(self.warnings)}'))

    def _clear_database(self):
        OrderItem.objects.all().delete()
        Order.objects.all().delete()
        Product.objects.all().delete()
        UserAccount.objects.all().delete()
        PickupPoint.objects.all().delete()
        OrderStatus.objects.all().delete()
        Category.objects.all().delete()
        Manufacturer.objects.all().delete()
        Supplier.objects.all().delete()
        Unit.objects.all().delete()

    def _load_pickup_points(self):
        rows = read_first_sheet(self.source_dir / 'Пункты выдачи_import.xlsx')
        for index, row in enumerate(rows, start=1):
            address = self._text(row[0])
            if address:
                PickupPoint.objects.create(number=index, address=address)

    def _load_users(self):
        rows = read_first_sheet(self.source_dir / 'user_import.xlsx')
        for row in rows[1:]:
            role_name = self._text(row[0])
            role = ROLE_MAP.get(role_name)
            if not role:
                self.warnings.append(f'Unknown user role: {role_name}')
                continue
            UserAccount.objects.create(
                role=role,
                full_name=self._text(row[1]),
                login=self._text(row[2]),
                password=self._text(row[3]),
            )

    def _load_products(self):
        rows = read_first_sheet(self.source_dir / 'Tovar.xlsx')
        media_products = settings.MEDIA_ROOT / 'products'
        media_products.mkdir(parents=True, exist_ok=True)
        self._copy_product_images(media_products)

        for row in rows[1:]:
            article = self._text(row[0])
            if not article:
                continue
            unit, _ = Unit.objects.get_or_create(name=self._text(row[2]))
            supplier, _ = Supplier.objects.get_or_create(name=self._text(row[4]))
            manufacturer, _ = Manufacturer.objects.get_or_create(name=self._text(row[5]))
            category, _ = Category.objects.get_or_create(name=self._text(row[6]))
            image_name = self._find_image_file(self._text(row[10]), media_products)

            Product.objects.create(
                article=article,
                name=self._text(row[1]),
                unit=unit,
                price=self._decimal(row[3]),
                supplier=supplier,
                manufacturer=manufacturer,
                category=category,
                discount=self._decimal(row[7]),
                stock=self._integer(row[8]),
                description=self._text(row[9]),
                image=f'products/{image_name}' if image_name else '',
            )

    def _load_orders(self):
        rows = read_first_sheet(self.source_dir / 'Заказ_import.xlsx')
        for row in rows[1:]:
            number = self._integer(row[0])
            status_name = self._text(row[7]).strip()
            status, _ = OrderStatus.objects.get_or_create(name=status_name)
            pickup_point = PickupPoint.objects.get(number=self._integer(row[4]))
            client = UserAccount.objects.filter(full_name=self._text(row[5])).first()
            order = Order.objects.create(
                number=number,
                order_date=self._date(row[2], f'order {number} order_date'),
                delivery_date=self._date(row[3], f'order {number} delivery_date'),
                pickup_point=pickup_point,
                client=client,
                receive_code=self._text(row[6]),
                status=status,
            )
            self._create_order_items(order, self._text(row[1]))

    def _create_order_items(self, order, items_text):
        tokens = [token.strip() for token in items_text.split(',') if token.strip()]
        if len(tokens) % 2:
            self.warnings.append(f'Order {order.number}: odd items token count: {items_text}')
            return
        for index in range(0, len(tokens), 2):
            article = tokens[index]
            quantity = self._integer(tokens[index + 1])
            product = Product.objects.filter(article=article).first()
            if not product:
                self.warnings.append(f'Order {order.number}: unknown product article {article}')
                continue
            OrderItem.objects.create(order=order, product=product, quantity=quantity)

    def _copy_product_images(self, media_products):
        for path in self.source_dir.glob('*.[Jj][Pp][Gg]'):
            shutil.copy2(path, media_products / path.name)

    def _find_image_file(self, source_name, media_products):
        if not source_name:
            return ''
        source_name_lower = source_name.lower()
        for path in media_products.iterdir():
            if path.name.lower() == source_name_lower:
                return path.name
        self.warnings.append(f'Product image not found: {source_name}')
        return ''

    def _write_warnings(self):
        warning_path = settings.BASE_DIR / 'data' / 'import_warnings.txt'
        if self.warnings:
            warning_path.write_text('\n'.join(self.warnings), encoding='utf-8')
        elif warning_path.exists():
            warning_path.unlink()

    def _text(self, value):
        return str(value or '').strip()

    def _integer(self, value):
        return int(Decimal(str(value).strip()))

    def _decimal(self, value):
        return Decimal(str(value or '0').strip().replace(',', '.'))

    def _date(self, value, field_name):
        raw = self._text(value)
        if not raw:
            return None
        try:
            serial = int(Decimal(raw))
            return date(1899, 12, 30) + timedelta(days=serial)
        except Exception:
            pass
        try:
            return datetime.strptime(raw, '%d.%m.%Y').date()
        except ValueError:
            self.warnings.append(f'Invalid date in {field_name}: {raw}')
            return None
