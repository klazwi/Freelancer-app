from rest_framework import serializers

from .models import Contractor, Invoice, InvoiceItem


class ContractorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contractor
        fields = [
            "id",
            "user",
            "nip",
            "regon",
            "name",
            "street",
            "building_number",
            "apartment_number",
            "postal_code",
            "city",
            "province",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "created_at", "updated_at"]


class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = [
            "id",
            "invoice",
            "name",
            "quantity",
            "unit",
            "unit_net_price",
            "vat_rate",
            "net_value",
            "vat_value",
            "gross_value",
        ]
        read_only_fields = ["id", "net_value", "vat_value", "gross_value"]

    def validate_invoice(self, invoice):
        request = self.context.get("request")
        if request is None or invoice.user_id != request.user.id:
            raise serializers.ValidationError("Faktura nie należy do zalogowanego użytkownika.")
        return invoice


class InvoiceSerializer(serializers.ModelSerializer):
    contractor = serializers.PrimaryKeyRelatedField(queryset=Contractor.objects.all())

    class Meta:
        model = Invoice
        fields = [
            "id",
            "user",
            "contractor",
            "invoice_number",
            "issue_date",
            "sale_date",
            "due_date",
            "payment_method",
            "status",
            "buyer_name_snapshot",
            "buyer_nip_snapshot",
            "buyer_address_snapshot",
            "total_net",
            "total_vat",
            "total_gross",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "buyer_name_snapshot",
            "buyer_nip_snapshot",
            "buyer_address_snapshot",
            "total_net",
            "total_vat",
            "total_gross",
            "created_at",
            "updated_at",
        ]

    def validate_contractor(self, contractor):
        request = self.context.get("request")
        if request is None or contractor.user_id != request.user.id:
            raise serializers.ValidationError("Kontrahent nie należy do zalogowanego użytkownika.")
        return contractor
