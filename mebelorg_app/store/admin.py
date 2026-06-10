from django.contrib import admin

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


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('article', 'short_name', 'category', 'manufacturer', 'supplier', 'price', 'discount', 'stock')
    list_filter = ('category', 'manufacturer', 'supplier')
    search_fields = ('article', 'name', 'description')

    def short_name(self, obj):
        return obj.name[:80]

    short_name.short_description = 'Наименование'


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('number', 'status', 'pickup_point', 'order_date', 'delivery_date', 'client')
    list_filter = ('status',)
    search_fields = ('number', 'client__full_name', 'receive_code')
    inlines = [OrderItemInline]


admin.site.register(Category)
admin.site.register(Supplier)
admin.site.register(Manufacturer)
admin.site.register(Unit)
admin.site.register(UserAccount)
admin.site.register(PickupPoint)
admin.site.register(OrderStatus)

# Register your models here.
