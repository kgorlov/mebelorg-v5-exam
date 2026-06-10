from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from PIL import Image

from .forms import LoginForm, OrderForm, ProductForm
from .models import Order, OrderItem, Product, UserAccount


ROLE_GUEST = 'guest'
ROLE_LABELS = {
    ROLE_GUEST: 'Гость',
    UserAccount.ROLE_CLIENT: 'Авторизированный клиент',
    UserAccount.ROLE_MANAGER: 'Менеджер',
    UserAccount.ROLE_ADMIN: 'Администратор',
}


def login_view(request):
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            user = UserAccount.objects.filter(
                login=form.cleaned_data['login'],
                password=form.cleaned_data['password'],
            ).first()
            if user:
                request.session['user_id'] = user.id
                request.session['role'] = user.role
                request.session.pop('editing_product_id', None)
                return redirect('product_list')
            messages.error(request, 'Неверный логин или пароль. Проверьте данные и повторите вход.')
    else:
        form = LoginForm()
    return render(request, 'login.html', _base_context(request, {'form': form, 'title': 'Вход'}))


def guest_login(request):
    request.session.flush()
    request.session['role'] = ROLE_GUEST
    return redirect('product_list')


def logout_view(request):
    request.session.flush()
    return redirect('login')


def product_list(request):
    role = _require_session_role(request)
    if not role:
        return redirect('login')

    products = Product.objects.select_related('category', 'manufacturer', 'supplier', 'unit')
    can_filter = role in [UserAccount.ROLE_MANAGER, UserAccount.ROLE_ADMIN]
    query = ''
    discount_range = 'all'
    sort = ''

    if can_filter:
        query = request.GET.get('q', '').strip()
        discount_range = request.GET.get('discount', 'all')
        sort = request.GET.get('sort', '')
        if query:
            products = _apply_text_search(products, query)
        products = _apply_discount_filter(products, discount_range)
        products = _apply_sort(products, sort)

    context = {
        'title': 'Список товаров',
        'products': products,
        'query': query,
        'discount_range': discount_range,
        'sort': sort,
        'can_filter': can_filter,
        'is_admin': role == UserAccount.ROLE_ADMIN,
        'can_open_orders': role in [UserAccount.ROLE_MANAGER, UserAccount.ROLE_ADMIN],
    }
    return render(request, 'product_list.html', _base_context(request, context))


def product_create(request):
    if not _require_role(request, UserAccount.ROLE_ADMIN):
        return redirect('login')
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save()
            _save_uploaded_image(product, form.cleaned_data.get('image_upload'))
            messages.success(request, 'Товар добавлен. Список обновлён.')
            return redirect('product_list')
        messages.error(request, 'Не удалось добавить товар. Исправьте ошибки в форме.')
    else:
        form = ProductForm()
    context = {
        'title': 'Добавление товара',
        'form': form,
        'product': None,
        'is_edit': False,
    }
    return render(request, 'product_form.html', _base_context(request, context))


def product_edit(request, pk):
    if not _require_role(request, UserAccount.ROLE_ADMIN):
        return redirect('login')
    product = get_object_or_404(Product, pk=pk)
    locked_id = request.session.get('editing_product_id')
    if request.method == 'GET' and locked_id and locked_id != product.id:
        messages.warning(
            request,
            'Сначала завершите или отмените редактирование открытого товара. '
            'Одновременно можно редактировать только один товар.',
        )
        return redirect('product_list')
    request.session['editing_product_id'] = product.id

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            product = form.save()
            _save_uploaded_image(product, form.cleaned_data.get('image_upload'))
            request.session.pop('editing_product_id', None)
            messages.success(request, 'Товар сохранён. Список обновлён.')
            return redirect('product_list')
        messages.error(request, 'Не удалось сохранить товар. Исправьте ошибки в форме.')
    else:
        form = ProductForm(instance=product)
    context = {
        'title': 'Редактирование товара',
        'form': form,
        'product': product,
        'is_edit': True,
    }
    return render(request, 'product_form.html', _base_context(request, context))


def product_edit_cancel(request):
    if not _require_role(request, UserAccount.ROLE_ADMIN):
        return redirect('login')
    request.session.pop('editing_product_id', None)
    next_url = request.GET.get('next') or reverse('product_list')
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = reverse('product_list')
    return redirect(next_url)


def product_delete(request, pk):
    if not _require_role(request, UserAccount.ROLE_ADMIN):
        return redirect('login')
    product = get_object_or_404(Product, pk=pk)
    if product.order_items.exists():
        messages.error(request, 'Удаление запрещено: товар присутствует в заказе.')
        return redirect('product_list')
    if request.method == 'POST':
        _delete_media_file(product.image.name)
        product.delete()
        messages.success(request, 'Товар удалён. Список обновлён.')
        return redirect('product_list')
    return render(
        request,
        'product_confirm_delete.html',
        _base_context(request, {'title': 'Удаление товара', 'product': product}),
    )


def order_list(request):
    role = _require_session_role(request)
    if role not in [UserAccount.ROLE_MANAGER, UserAccount.ROLE_ADMIN]:
        return redirect('login')
    orders = Order.objects.select_related('status', 'pickup_point', 'client').prefetch_related(
        'items__product',
    )
    context = {
        'title': 'Заказы',
        'orders': orders,
        'is_admin': role == UserAccount.ROLE_ADMIN,
    }
    return render(request, 'order_list.html', _base_context(request, context))


def order_create(request):
    if not _require_role(request, UserAccount.ROLE_ADMIN):
        return redirect('login')
    if request.method == 'POST':
        form = OrderForm(request.POST)
        if form.is_valid() and _save_order_form(form):
            messages.success(request, 'Заказ добавлен. Список обновлён.')
            return redirect('order_list')
        messages.error(request, 'Не удалось добавить заказ. Исправьте ошибки в форме.')
    else:
        form = OrderForm()
    return render(
        request,
        'order_form.html',
        _base_context(request, {'title': 'Добавление заказа', 'form': form, 'order': None}),
    )


def order_edit(request, pk):
    if not _require_role(request, UserAccount.ROLE_ADMIN):
        return redirect('login')
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        form = OrderForm(request.POST, instance=order)
        if form.is_valid() and _save_order_form(form):
            messages.success(request, 'Заказ сохранён. Список обновлён.')
            return redirect('order_list')
        messages.error(request, 'Не удалось сохранить заказ. Исправьте ошибки в форме.')
    else:
        form = OrderForm(instance=order)
    return render(
        request,
        'order_form.html',
        _base_context(request, {'title': 'Редактирование заказа', 'form': form, 'order': order}),
    )


def order_delete(request, pk):
    if not _require_role(request, UserAccount.ROLE_ADMIN):
        return redirect('login')
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        order.delete()
        messages.success(request, 'Заказ удалён. Список обновлён.')
        return redirect('order_list')
    return render(
        request,
        'order_confirm_delete.html',
        _base_context(request, {'title': 'Удаление заказа', 'order': order}),
    )


def _base_context(request, context=None):
    context = context or {}
    role = request.session.get('role')
    user = None
    if request.session.get('user_id'):
        user = UserAccount.objects.filter(pk=request.session['user_id']).first()
    context.update(
        {
            'current_user': user,
            'current_role': role,
            'role_label': ROLE_LABELS.get(role, ''),
            'user_display': user.full_name if user else ROLE_LABELS.get(role, ''),
            'app_name': 'МебельОрг',
        },
    )
    return context


def _require_session_role(request):
    role = request.session.get('role')
    if role == ROLE_GUEST:
        return role
    user_id = request.session.get('user_id')
    if not user_id:
        return None
    user = UserAccount.objects.filter(pk=user_id).first()
    if not user:
        request.session.flush()
        return None
    request.session['role'] = user.role
    return user.role


def _require_role(request, *roles):
    role = _require_session_role(request)
    return role in roles


def _apply_discount_filter(products, discount_range):
    if discount_range == '0-10':
        return products.filter(discount__gte=0, discount__lt=Decimal('11'))
    if discount_range == '11-14':
        return products.filter(discount__gte=Decimal('11'), discount__lt=Decimal('15'))
    if discount_range == '15':
        return products.filter(discount__gte=Decimal('15'))
    return products


def _apply_text_search(products, query):
    text_fields = [
        'article',
        'name',
        'description',
        'category__name',
        'manufacturer__name',
        'supplier__name',
        'unit__name',
    ]
    for token in query.split():
        token_filter = Q()
        for field in text_fields:
            token_filter |= Q(**{f'{field}__icontains': token})
        products = products.filter(token_filter)
    return products


def _apply_sort(products, sort):
    sort_map = {
        'price_asc': 'price',
        'price_desc': '-price',
        'stock_asc': 'stock',
        'stock_desc': '-stock',
    }
    return products.order_by(sort_map.get(sort, 'name'))


def _save_order_form(form):
    items, errors = _parse_order_items(form.cleaned_data['items_text'])
    if errors:
        form.add_error('items_text', ' '.join(errors))
        return False

    order = form.save(commit=False)
    if not order.number:
        max_number = Order.objects.aggregate(value=Max('number'))['value'] or 0
        order.number = max_number + 1
    order.save()

    OrderItem.objects.filter(order=order).delete()
    for product, quantity in items:
        OrderItem.objects.create(order=order, product=product, quantity=quantity)
    return True


def _parse_order_items(items_text):
    errors = []
    items = []
    tokens = [token.strip() for token in items_text.split(',') if token.strip()]
    if not tokens:
        return items, ['Добавьте хотя бы один артикул товара.']
    if len(tokens) % 2:
        return items, ['Состав заказа должен состоять из пар: артикул, количество.']
    for index in range(0, len(tokens), 2):
        article = tokens[index]
        try:
            quantity_decimal = Decimal(tokens[index + 1])
        except Exception:
            errors.append(f'Количество для артикула {article} должно быть целым положительным числом.')
            continue
        if quantity_decimal != quantity_decimal.to_integral_value() or quantity_decimal <= 0:
            errors.append(f'Количество для артикула {article} должно быть целым положительным числом.')
            continue
        quantity = int(quantity_decimal)
        product = Product.objects.filter(article=article).first()
        if not product:
            errors.append(f'Артикул {article} не найден.')
            continue
        items.append((product, quantity))
    return items, errors


def _save_uploaded_image(product, uploaded_file):
    if not uploaded_file:
        return
    products_dir = settings.MEDIA_ROOT / 'products'
    products_dir.mkdir(parents=True, exist_ok=True)

    suffix = Path(uploaded_file.name).suffix.lower() or '.jpg'
    filename = f'product_{product.pk}_{int(timezone.now().timestamp())}{suffix}'
    target = products_dir / filename

    image = Image.open(uploaded_file)
    if image.mode not in ['RGB', 'RGBA']:
        image = image.convert('RGB')
    image.thumbnail((300, 200))
    image.save(target)

    old_name = product.image.name
    product.image = f'products/{filename}'
    product.save(update_fields=['image'])
    _delete_media_file(old_name, keep=product.image.name)


def _delete_media_file(name, keep=None):
    if not name or name == keep:
        return
    path = (settings.MEDIA_ROOT / name).resolve()
    media_root = settings.MEDIA_ROOT.resolve()
    if media_root not in path.parents:
        return
    if path.exists() and path.is_file():
        path.unlink()
