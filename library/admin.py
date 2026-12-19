from django.contrib import admin

from .models import Item, Loan


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "title", "year", "status", "borrowed_by", "borrowed_on")
    list_filter = ("kind", "year")
    search_fields = ("title", "author", "publisher", "isbn")


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("id", "item", "member_name", "borrowed_on", "due_on", "returned_on", "fee")
    list_filter = ("returned_on",)
    search_fields = ("member_name", "item__title")
