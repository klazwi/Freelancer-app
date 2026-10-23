from decimal import Decimal

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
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
    quantity = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    unit_net_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00")
    )

    class Meta:
        model = InvoiceItem
        fields = [
            "id",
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


class InvoiceSerializer(serializers.ModelSerializer):
    contractor = serializers.PrimaryKeyRelatedField(queryset=Contractor.objects.all())
    items = InvoiceItemSerializer(many=True, required=False)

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
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "invoice_number",
            "status",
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

    def validate(self, attrs):
        if self.instance is not None and self.instance.status != "draft":
            raise serializers.ValidationError(
                "Edycja jest możliwa tylko dla faktury w stanie szkicu. "
                "Wystawionej lub opłaconej faktury nie można zmieniać."
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items", [])
        invoice = Invoice.objects.create(**validated_data)
        self._create_items(invoice, items)
        invoice.recalculate_totals()
        return invoice

    @transaction.atomic
    def update(self, instance, validated_data):
        items = validated_data.pop("items", None)
        instance = super().update(instance, validated_data)
        # Przesłanie "items" zastępuje całą listę pozycji
        if items is not None:
            instance.items.all().delete()
            self._create_items(instance, items)
        instance.recalculate_totals()
        return instance

    @staticmethod
    def _create_items(invoice, items):
        for item in items:
            InvoiceItem.objects.create(invoice=invoice, **item)


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["id", "username", "password"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        try:
            validate_password(attrs["password"], user=User(username=attrs["username"]))
        except DjangoValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)})
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)
