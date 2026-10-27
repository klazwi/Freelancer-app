from django.contrib import admin
from .models import Contractor, Invoice, InvoiceItem, Expense, SellerProfile


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "nip", "city", "email", "user")
    search_fields = ("name", "nip")


@admin.register(Contractor)
class ContractorAdmin(admin.ModelAdmin):
    list_display = ("name", "nip", "regon", "city", "postal_code", "user", "is_deleted")
    search_fields = ("name", "nip", "regon")
    list_filter = ("is_deleted", "province")


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 1
    readonly_fields = ("net_value", "vat_value", "gross_value")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        "invoice_number",
        "buyer_name_snapshot",
        "issue_date",
        "due_date",
        "total_net",
        "total_vat",
        "total_gross",
        "status",
        "is_deleted",
    )
    search_fields = ("invoice_number", "buyer_name_snapshot", "buyer_nip_snapshot")
    list_filter = ("status", "payment_method", "is_deleted")
    readonly_fields = (
        "total_net",
        "total_vat",
        "total_gross",
        "buyer_name_snapshot",
        "buyer_nip_snapshot",
        "buyer_address_snapshot",
    )
    inlines = [InvoiceItemInline]


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "expense_date",
        "net_amount",
        "vat_amount",
        "gross_amount",
        "contractor",
        "is_deleted",
    )
    search_fields = ("title", "notes")
    list_filter = ("category", "vat_rate", "is_deleted")
    readonly_fields = ("vat_amount", "gross_amount")