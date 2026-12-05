from decimal import Decimal

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from . import tax_config
from .gus_service import GusBirService
from .models import Contractor, Expense, Invoice, InvoiceItem, SellerProfile


def ensure_owned_by_request_user(obj, context, message):
    request = context.get("request")
    if request is None or obj.user_id != request.user.id:
        raise serializers.ValidationError(message)
    return obj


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


class SellerProfileSerializer(serializers.ModelSerializer):
    # Dłuższe limity na wejściu: myślniki/spacje są usuwane w walidacji przed zapisem
    nip = serializers.CharField(max_length=13)
    bank_account = serializers.CharField(max_length=40, required=False, allow_blank=True)
    address = serializers.CharField(read_only=True)

    class Meta:
        model = SellerProfile
        fields = [
            "name",
            "nip",
            "street",
            "building_number",
            "apartment_number",
            "postal_code",
            "city",
            "address",
            "bank_account",
            "email",
            "phone",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate_nip(self, nip):
        try:
            return GusBirService.validate_nip(nip)
        except ValueError as e:
            raise serializers.ValidationError(str(e))

    def validate_bank_account(self, value):
        # Zapis bez spacji; polski NRB ma 26 cyfr (opcjonalnie z prefiksem PL)
        clean = value.replace(" ", "").upper()
        digits = clean[2:] if clean.startswith("PL") else clean
        if clean and not (digits.isdigit() and len(digits) == 26):
            raise serializers.ValidationError("Numer konta musi mieć 26 cyfr (format NRB, opcjonalnie z PL).")
        return clean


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
            "ksef_status",
            "ksef_number",
            "ksef_error",
            "ksef_sent_at",
            "ksef_xml_hash",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "invoice_number",
            "status",
            "ksef_status",
            "ksef_number",
            "ksef_error",
            "ksef_sent_at",
            "ksef_xml_hash",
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
        return ensure_owned_by_request_user(
            contractor, self.context, "Kontrahent nie należy do zalogowanego użytkownika."
        )

    def validate(self, attrs):
        if self.instance is not None and self.instance.status != "draft":
            raise serializers.ValidationError(
                "Edycja jest możliwa tylko dla faktury w stanie szkicu. "
                "Wystawionej lub opłaconej faktury nie można zmieniać."
            )
        # Przy PATCH brakujące daty bierzemy z zapisanej faktury
        issue_date = attrs.get("issue_date", getattr(self.instance, "issue_date", None))
        due_date = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if issue_date and due_date and due_date < issue_date:
            raise serializers.ValidationError(
                {"due_date": "Termin płatności nie może być wcześniejszy niż data wystawienia."}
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


class ExpenseSerializer(serializers.ModelSerializer):
    contractor = serializers.PrimaryKeyRelatedField(
        queryset=Contractor.objects.all(), allow_null=True, required=False
    )
    net_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00")
    )
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Expense
        fields = [
            "id",
            "user",
            "contractor",
            "title",
            "category",
            "category_label",
            "expense_date",
            "net_amount",
            "vat_rate",
            "vat_amount",
            "gross_amount",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "vat_amount", "gross_amount", "created_at", "updated_at"]

    def validate_contractor(self, contractor):
        if contractor is None:
            return None
        return ensure_owned_by_request_user(
            contractor, self.context, "Kontrahent nie należy do zalogowanego użytkownika."
        )


# --- Parametry zapytań i odpowiedzi endpointów raportowych --------------------------

def _money(**kwargs):
    return serializers.DecimalField(max_digits=14, decimal_places=2, **kwargs)


class YearQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(
        min_value=2000, max_value=2100, default=lambda: timezone.localdate().year,
        help_text="Rok raportu (domyślnie bieżący).",
    )


class TaxEstimateQuerySerializer(YearQuerySerializer):
    month = serializers.IntegerField(
        min_value=1, max_value=12, default=lambda: timezone.localdate().month,
        help_text="Miesiąc 1–12 (domyślnie bieżący).",
    )
    form = serializers.ChoiceField(
        choices=["liniowy", "ryczalt"], help_text="Forma opodatkowania."
    )
    zus = serializers.ChoiceField(
        choices=list(tax_config.ZUS_SOCIAL_VARIANTS), required=False,
        help_text="Wariant składek społecznych ZUS (domyślnie pełny ZUS).",
    )


class CategoryTotalsSerializer(serializers.Serializer):
    category = serializers.CharField()
    label = serializers.CharField()
    count = serializers.IntegerField()
    net = _money()
    vat = _money()
    gross = _money()


class InvoiceSummarySerializer(serializers.Serializer):
    count = serializers.IntegerField()
    total_gross = _money(help_text="Suma brutto wszystkich faktur spełniających filtry.")
    paid_gross = _money(help_text="Suma brutto faktur opłaconych.")


class ExpenseSummarySerializer(serializers.Serializer):
    count = serializers.IntegerField()
    net = _money()
    vat = _money()
    gross = _money()
    by_category = CategoryTotalsSerializer(many=True)


class MonthSummarySerializer(serializers.Serializer):
    month = serializers.IntegerField()
    revenue_net = _money()
    costs_net = _money()
    profit_net = _money()


class YearTotalsSerializer(serializers.Serializer):
    revenue_net = _money()
    costs_net = _money()
    profit_net = _money()
    vat_due = _money(help_text="VAT należny z faktur wystawionych i opłaconych.")
    vat_input = _money(help_text="VAT naliczony z wydatków.")
    vat_balance = _money(help_text="VAT należny minus naliczony.")


class DashboardSummarySerializer(serializers.Serializer):
    year = serializers.IntegerField()
    months = MonthSummarySerializer(many=True)
    totals = YearTotalsSerializer()


class TaxEstimateSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    form = serializers.CharField()
    config_year = serializers.IntegerField()
    revenue_net = _money()
    costs_net = _money()
    social_contributions = _money()
    income = _money(allow_null=True, help_text="Dochód (tylko liniowy).")
    health_contribution = _money(allow_null=True, help_text="null, gdy brak parametrów w tax_config.py.")
    health_deduction = _money()
    tax_base = _money()
    tax_rate = serializers.DecimalField(max_digits=5, decimal_places=4)
    tax = _money()
    total_burden = _money(help_text="Podatek + składki społeczne + zdrowotna.")
    warnings = serializers.ListField(child=serializers.CharField())


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    # Dane firmy zakładane razem z kontem – trafiają do SellerProfile (sekcja "O mnie", PDF)
    company = SellerProfileSerializer(write_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "password", "company"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        try:
            validate_password(attrs["password"], user=User(username=attrs["username"]))
        except DjangoValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        company = validated_data.pop("company")
        user = User.objects.create_user(email=company.get("email", ""), **validated_data)
        SellerProfile.objects.create(user=user, **company)
        return user

    def to_representation(self, user):
        data = super().to_representation(user)
        data["company"] = SellerProfileSerializer(user.seller_profile).data
        return data
