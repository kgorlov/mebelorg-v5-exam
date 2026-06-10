from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class NamedModel(models.Model):
    name = models.CharField('Наименование', max_length=255, unique=True)

    class Meta:
        abstract = True
        ordering = ['name']

    def __str__(self):
        return self.name


class Category(NamedModel):
    class Meta(NamedModel.Meta):
        verbose_name = 'Категория товара'
        verbose_name_plural = 'Категории товаров'


class Supplier(NamedModel):
    class Meta(NamedModel.Meta):
        verbose_name = 'Поставщик'
        verbose_name_plural = 'Поставщики'


class Manufacturer(NamedModel):
    class Meta(NamedModel.Meta):
        verbose_name = 'Производитель'
        verbose_name_plural = 'Производители'


class Unit(NamedModel):
    class Meta(NamedModel.Meta):
        verbose_name = 'Единица измерения'
        verbose_name_plural = 'Единицы измерения'


class UserAccount(models.Model):
    ROLE_ADMIN = 'admin'
    ROLE_MANAGER = 'manager'
    ROLE_CLIENT = 'client'

    ROLE_CHOICES = [
        (ROLE_ADMIN, 'Администратор'),
        (ROLE_MANAGER, 'Менеджер'),
        (ROLE_CLIENT, 'Авторизированный клиент'),
    ]

    role = models.CharField('Роль', max_length=20, choices=ROLE_CHOICES)
    full_name = models.CharField('ФИО', max_length=255)
    login = models.EmailField('Логин', unique=True)
    password = models.CharField('Пароль', max_length=128)

    class Meta:
        ordering = ['full_name']
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    def __str__(self):
        return f'{self.full_name} ({self.get_role_display()})'


class Product(models.Model):
    article = models.CharField('Артикул', max_length=30, unique=True)
    name = models.TextField('Наименование товара')
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, verbose_name='Единица измерения')
    price = models.DecimalField(
        'Цена',
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0'))],
    )
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, verbose_name='Поставщик')
    manufacturer = models.ForeignKey(Manufacturer, on_delete=models.PROTECT, verbose_name='Производитель')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, verbose_name='Категория товара')
    discount = models.DecimalField(
        'Действующая скидка',
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(Decimal('0'))],
    )
    stock = models.PositiveIntegerField('Кол-во на складе', default=0)
    description = models.TextField('Описание товара', blank=True)
    image = models.FileField('Фото', upload_to='products/', blank=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Товар'
        verbose_name_plural = 'Товары'

    def __str__(self):
        return self.name

    @property
    def has_discount(self):
        return self.discount > 0

    @property
    def final_price(self):
        return (self.price * (Decimal('100') - self.discount) / Decimal('100')).quantize(Decimal('0.01'))

    @property
    def row_state(self):
        if self.stock == 0:
            return 'out-of-stock'
        if self.discount > 15:
            return 'big-discount'
        return ''


class PickupPoint(models.Model):
    number = models.PositiveIntegerField('Номер пункта выдачи', unique=True)
    address = models.TextField('Адрес')

    class Meta:
        ordering = ['number']
        verbose_name = 'Пункт выдачи'
        verbose_name_plural = 'Пункты выдачи'

    def __str__(self):
        return self.address


class OrderStatus(NamedModel):
    class Meta(NamedModel.Meta):
        verbose_name = 'Статус заказа'
        verbose_name_plural = 'Статусы заказов'


class Order(models.Model):
    number = models.PositiveIntegerField('Номер заказа', unique=True)
    order_date = models.DateField('Дата заказа', blank=True, null=True)
    delivery_date = models.DateField('Дата выдачи', blank=True, null=True)
    pickup_point = models.ForeignKey(PickupPoint, on_delete=models.PROTECT, verbose_name='Адрес пункта выдачи')
    client = models.ForeignKey(
        UserAccount,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        limit_choices_to={'role': UserAccount.ROLE_CLIENT},
        verbose_name='ФИО авторизированного клиента',
    )
    receive_code = models.CharField('Код для получения', max_length=20, blank=True)
    status = models.ForeignKey(OrderStatus, on_delete=models.PROTECT, verbose_name='Статус заказа')

    class Meta:
        ordering = ['number']
        verbose_name = 'Заказ'
        verbose_name_plural = 'Заказы'

    def __str__(self):
        return f'Заказ №{self.number}'

    @property
    def items_text(self):
        parts = []
        for item in self.items.select_related('product').all():
            parts.extend([item.product.article, str(item.quantity)])
        return ', '.join(parts)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', verbose_name='Заказ')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='order_items', verbose_name='Товар')
    quantity = models.PositiveIntegerField('Количество', validators=[MinValueValidator(1)])

    class Meta:
        ordering = ['id']
        verbose_name = 'Состав заказа'
        verbose_name_plural = 'Состав заказов'

    def __str__(self):
        return f'{self.product.article}: {self.quantity}'
