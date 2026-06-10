from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from .models import (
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


class ExamRequirementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.unit = Unit.objects.create(name='шт')
        cls.supplier = Supplier.objects.create(name='Поставщик')
        cls.manufacturer = Manufacturer.objects.create(name='RIDBERG')
        cls.category = Category.objects.create(name='Шкафы')
        cls.status = OrderStatus.objects.create(name='Новый')
        cls.pickup_point = PickupPoint.objects.create(number=1, address='Пункт выдачи 1')

        cls.admin = UserAccount.objects.create(
            role=UserAccount.ROLE_ADMIN,
            full_name='Администратор Системы',
            login='admin@example.com',
            password='admin',
        )
        cls.manager = UserAccount.objects.create(
            role=UserAccount.ROLE_MANAGER,
            full_name='Менеджер Системы',
            login='manager@example.com',
            password='manager',
        )
        cls.client_user = UserAccount.objects.create(
            role=UserAccount.ROLE_CLIENT,
            full_name='Клиент Системы',
            login='client@example.com',
            password='client',
        )

        cls.discounted = cls._product('A001', 'Шкаф высокий', Decimal('1000.00'), Decimal('20'), 5)
        cls.regular = cls._product('B002', 'Стол письменный', Decimal('500.00'), Decimal('5'), 3)
        cls.out_of_stock = cls._product('C003', 'Комод пустой', Decimal('700.00'), Decimal('0'), 0)
        cls.order = Order.objects.create(
            number=1,
            pickup_point=cls.pickup_point,
            client=cls.client_user,
            status=cls.status,
        )
        OrderItem.objects.create(order=cls.order, product=cls.discounted, quantity=2)

    @classmethod
    def _product(cls, article, name, price, discount, stock):
        return Product.objects.create(
            article=article,
            name=name,
            unit=cls.unit,
            price=price,
            supplier=cls.supplier,
            manufacturer=cls.manufacturer,
            category=cls.category,
            discount=discount,
            stock=stock,
            description=f'Описание {name}',
        )

    def login_as(self, user):
        client = Client()
        response = client.post(
            reverse('login'),
            {'login': user.login, 'password': user.password},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        return client

    def test_guest_and_client_have_readonly_product_list_without_filters(self):
        guest = Client()
        response = guest.get(reverse('guest_login'), follow=True)
        self.assertContains(response, 'Шкаф высокий')
        self.assertNotContains(response, 'Поиск по текстовым полям')
        self.assertNotContains(response, 'Добавить товар')

        client = self.login_as(self.client_user)
        response = client.get(reverse('product_list'))
        self.assertContains(response, self.client_user.full_name)
        self.assertContains(response, 'Шкаф высокий')
        self.assertNotContains(response, 'Поиск по текстовым полям')
        self.assertRedirects(client.get(reverse('order_list')), reverse('login'))

    def test_manager_can_filter_sort_search_and_view_orders_without_crud(self):
        manager = self.login_as(self.manager)

        response = manager.get(reverse('product_list'))
        self.assertContains(response, 'Поиск по текстовым полям')
        self.assertContains(response, 'Все диапазоны')
        self.assertNotContains(response, 'Добавить товар')

        response = manager.get(reverse('product_list'), {'q': 'RIDBERG высокий', 'discount': '15', 'sort': 'price_desc'})
        products = list(response.context['products'])
        self.assertEqual(products, [self.discounted])

        response = manager.get(reverse('order_list'))
        self.assertContains(response, 'Заказы')
        self.assertContains(response, 'A001, 2')
        self.assertNotContains(response, 'Добавить заказ')

    def test_admin_can_open_product_and_order_crud_interfaces(self):
        admin = self.login_as(self.admin)

        response = admin.get(reverse('product_list'))
        self.assertContains(response, 'Добавить товар')
        self.assertContains(response, 'Редактировать')
        self.assertContains(response, 'Удалить')

        response = admin.get(reverse('product_edit', args=[self.regular.pk]))
        self.assertContains(response, 'ID товара')
        self.assertContains(response, 'Стол письменный')
        self.assertContains(response, 'Текущее изображение')

        response = admin.get(reverse('order_list'))
        self.assertContains(response, 'Добавить заказ')
        self.assertContains(response, 'Редактировать')
        self.assertContains(response, 'Удалить')

        response = admin.get(reverse('order_edit', args=[self.order.pk]))
        self.assertContains(response, 'Артикулы заказа')
        self.assertContains(response, 'A001, 2')
        self.assertContains(response, 'Статус заказа')
        self.assertContains(response, 'Адрес пункта выдачи')
        self.assertContains(response, 'Код для получения')

    def test_product_delete_is_blocked_when_product_is_used_in_order(self):
        admin = self.login_as(self.admin)
        response = admin.post(reverse('product_delete', args=[self.discounted.pk]), follow=True)
        self.assertContains(response, 'Удаление запрещено')
        self.assertTrue(Product.objects.filter(pk=self.discounted.pk).exists())

    def test_order_create_and_delete_are_admin_only(self):
        manager = self.login_as(self.manager)
        self.assertRedirects(manager.get(reverse('order_create')), reverse('login'))

        admin = self.login_as(self.admin)
        response = admin.post(
            reverse('order_create'),
            {
                'items_text': 'B002, 1',
                'status': self.status.pk,
                'pickup_point': self.pickup_point.pk,
                'client': self.client_user.pk,
                'order_date': '2026-06-10',
                'delivery_date': '2026-06-11',
            },
            follow=True,
        )
        self.assertContains(response, 'Заказ добавлен')
        created = Order.objects.get(number=2)
        self.assertEqual(created.items.get().product, self.regular)

        response = admin.post(reverse('order_delete', args=[created.pk]), follow=True)
        self.assertContains(response, 'Заказ удалён')
        self.assertFalse(Order.objects.filter(pk=created.pk).exists())

    def test_order_items_validation_rejects_bad_quantities_and_unknown_articles(self):
        admin = self.login_as(self.admin)
        base_data = {
            'status': self.status.pk,
            'pickup_point': self.pickup_point.pk,
            'client': self.client_user.pk,
            'receive_code': '123',
            'order_date': '2026-06-10',
            'delivery_date': '2026-06-11',
        }

        response = admin.post(reverse('order_create'), {**base_data, 'items_text': 'B002, 1.5'})
        self.assertContains(response, 'Количество должно быть целым положительным числом')

        response = admin.post(reverse('order_create'), {**base_data, 'items_text': 'BAD, 1'})
        self.assertContains(response, 'Артикул BAD не найден')

    def test_product_price_discount_stock_validation_and_image_upload_field(self):
        admin = self.login_as(self.admin)
        response = admin.post(
            reverse('product_create'),
            {
                'article': 'D004',
                'name': 'Новый товар',
                'category': self.category.pk,
                'description': 'Описание',
                'manufacturer': self.manufacturer.pk,
                'supplier': self.supplier.pk,
                'price': '-1',
                'unit': self.unit.pk,
                'stock': '-1',
                'discount': '101',
            },
        )
        self.assertContains(response, 'Стоимость товара не может быть отрицательной')
        self.assertContains(response, 'Количество на складе не может быть отрицательным')
        self.assertContains(response, 'Скидка не может превышать 100%')

        response = admin.get(reverse('product_create'))
        self.assertContains(response, 'Загрузить новое фото')
        self.assertContains(response, '300×200')

    def test_login_error_message_has_heading(self):
        response = Client().post(
            reverse('login'),
            {'login': 'missing@example.com', 'password': 'bad'},
            follow=True,
        )
        self.assertContains(response, 'Ошибка:')
        self.assertContains(response, 'Неверный логин или пароль')

    def test_uploaded_image_field_rejects_non_images(self):
        admin = self.login_as(self.admin)
        upload = SimpleUploadedFile('bad.txt', b'not an image', content_type='text/plain')
        response = admin.post(
            reverse('product_create'),
            {
                'article': 'E005',
                'name': 'Товар с плохим фото',
                'category': self.category.pk,
                'description': 'Описание',
                'manufacturer': self.manufacturer.pk,
                'supplier': self.supplier.pk,
                'price': '100.00',
                'unit': self.unit.pk,
                'stock': '1',
                'discount': '0',
                'image_upload': upload,
            },
        )
        self.assertContains(response, 'Загрузите корректное изображение')
