from decimal import Decimal

from django import forms

from .models import Order, Product, UserAccount


class LoginForm(forms.Form):
    login = forms.EmailField(label='Логин')
    password = forms.CharField(label='Пароль', widget=forms.PasswordInput)


class ProductForm(forms.ModelForm):
    image_upload = forms.ImageField(
        label='Загрузить новое фото',
        required=False,
        error_messages={'invalid_image': 'Загрузите корректное изображение.'},
    )
    stock = forms.IntegerField(
        label='Кол-во на складе',
        min_value=0,
        error_messages={'min_value': 'Количество на складе не может быть отрицательным.'},
    )

    class Meta:
        model = Product
        fields = [
            'article',
            'name',
            'category',
            'description',
            'manufacturer',
            'supplier',
            'price',
            'unit',
            'stock',
            'discount',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
            'name': forms.Textarea(attrs={'rows': 2}),
        }

    def clean_price(self):
        price = self.cleaned_data['price']
        if price < 0:
            raise forms.ValidationError('Стоимость товара не может быть отрицательной.')
        return price

    def clean_discount(self):
        discount = self.cleaned_data['discount']
        if discount < 0:
            raise forms.ValidationError('Скидка не может быть отрицательной.')
        if discount > 100:
            raise forms.ValidationError('Скидка не может превышать 100%.')
        return discount

    def clean_stock(self):
        stock = self.cleaned_data['stock']
        if stock < 0:
            raise forms.ValidationError('Количество на складе не может быть отрицательным.')
        return stock


class OrderForm(forms.ModelForm):
    items_text = forms.CharField(
        label='Артикулы заказа',
        help_text='Укажите пары "артикул, количество", например: А112Т4, 2, G843H5, 1.',
        widget=forms.Textarea(attrs={'rows': 3}),
    )

    class Meta:
        model = Order
        fields = ['status', 'pickup_point', 'client', 'receive_code', 'order_date', 'delivery_date']
        widgets = {
            'order_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'delivery_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['client'].queryset = UserAccount.objects.filter(role=UserAccount.ROLE_CLIENT)
        self.fields['order_date'].input_formats = ['%Y-%m-%d']
        self.fields['delivery_date'].input_formats = ['%Y-%m-%d']
        if self.instance.pk and 'items_text' not in self.initial:
            self.initial['items_text'] = self.instance.items_text

    def clean_items_text(self):
        value = self.cleaned_data['items_text']
        tokens = [token.strip() for token in value.split(',') if token.strip()]
        if not tokens:
            raise forms.ValidationError('Добавьте хотя бы один артикул товара.')
        if len(tokens) % 2:
            raise forms.ValidationError('Состав заказа должен состоять из пар: артикул, количество.')
        for index in range(1, len(tokens), 2):
            try:
                quantity_value = Decimal(tokens[index])
            except Exception as exc:
                raise forms.ValidationError('Количество должно быть целым положительным числом.') from exc
            if quantity_value != quantity_value.to_integral_value() or quantity_value <= 0:
                raise forms.ValidationError('Количество должно быть целым положительным числом.')
        return value
