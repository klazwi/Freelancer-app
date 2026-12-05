from decimal import Decimal, ROUND_HALF_UP
from django.db import models
from django.db.models import Sum
from django.contrib.auth.models import User
from django.utils import timezone


class SoftDeleteQuerySet(models.QuerySet):
    def delete(self):
        return super().update(is_deleted=True, deleted_at=timezone.now())


class ActiveObjectsManager(models.Manager):
    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db).filter(is_deleted=False)


class SoftDeleteModel(models.Model):
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActiveObjectsManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])


class Contractor(SoftDeleteModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="contractors")
    nip = models.CharField(max_length=10, db_index=True)
    regon = models.CharField(max_length=14, blank=True, default="")
    name = models.CharField(max_length=255)
    street = models.CharField(max_length=150, blank=True, default="")
    building_number = models.CharField(max_length=20, blank=True, default="")
    apartment_number = models.CharField(max_length=20, blank=True, default="")
    postal_code = models.CharField(max_length=10)
    city = models.CharField(max_length=100)
    province = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        db_table = "contractors"
        verbose_name = "Kontrahent"
        verbose_name_plural = "Kontrahenci"

    def __str__(self):
        return f"{self.name} (NIP: {self.nip})"


class SellerProfile(models.Model):
    # Dane sprzedawcy (firmy użytkownika) drukowane na fakturze i widoczne w sekcji "O mnie"
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="seller_profile")
    name = models.CharField(max_length=255)
    nip = models.CharField(max_length=10)
    street = models.CharField(max_length=150, blank=True, default="")
    building_number = models.CharField(max_length=20, blank=True, default="")
    apartment_number = models.CharField(max_length=20, blank=True, default="")
    postal_code = models.CharField(max_length=10)
    city = models.CharField(max_length=100)
    bank_account = models.CharField(max_length=34, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "seller_profiles"
        verbose_name = "Profil sprzedawcy"
        verbose_name_plural = "Profile sprzedawców"

    @property
    def address(self):
        apt = f"/{self.apartment_number}" if self.apartment_number else ""
        street_part = f"{self.street} {self.building_number}{apt}".strip()
        return f"{street_part}, {self.postal_code} {self.city}".strip(", ")

    def __str__(self):
        return f"{self.name} (NIP: {self.nip})"


class InvoiceSequence(models.Model):
    # Licznik numeracji faktur per użytkownik i rok (blokowany przez select_for_update)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="invoice_sequences")
    year = models.PositiveSmallIntegerField()
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "invoice_sequences"
        verbose_name = "Sekwencja numeracji faktur"
        verbose_name_plural = "Sekwencje numeracji faktur"
        constraints = [
            models.UniqueConstraint(fields=["user", "year"], name="unique_user_year_sequence")
        ]

    def __str__(self):
        return f"{self.user} {self.year}: {self.last_number}"


class Invoice(SoftDeleteModel):
    STATUS_CHOICES = [
        ("draft", "Szkic"),
        ("issued", "Wystawiona"),
        ("paid", "Opłacona"),
    ]
    PAYMENT_METHODS = [
        ("transfer", "Przelew bankowy"),
        ("cash", "Gotówka"),
        ("card", "Karta płatnicza"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="invoices")
    contractor = models.ForeignKey(
        Contractor, on_delete=models.PROTECT, related_name="invoices"
    )
    # Numer nadawany dopiero przy wystawieniu (invoice_service.issue_invoice); szkic ma NULL
    invoice_number = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    issue_date = models.DateField(default=timezone.localdate)
    sale_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField()
    payment_method = models.CharField(
        max_length=20, choices=PAYMENT_METHODS, default="transfer"
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="draft", db_index=True
    )

    # Migawka danych nabywcy z dnia wystawienia faktury (spójność historyczna)
    buyer_name_snapshot = models.CharField(max_length=255, blank=True, default="")
    buyer_nip_snapshot = models.CharField(max_length=10, blank=True, default="")
    buyer_address_snapshot = models.CharField(max_length=255, blank=True, default="")

    # Sumy faktury wyliczane z pozycji (InvoiceItem)
    total_net = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    total_vat = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    total_gross = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.TextField(blank=True, default="")

    # Wynik wysyłki do KSeF (środowisko testowe MF) – zapisywany przez ksef_service
    KSEF_STATUS_CHOICES = [
        ("none", "Nie wysłano"),
        ("accepted", "Przyjęta"),
        ("rejected", "Odrzucona"),
    ]
    ksef_status = models.CharField(max_length=10, choices=KSEF_STATUS_CHOICES, default="none")
    ksef_number = models.CharField(max_length=64, null=True, blank=True)
    ksef_error = models.TextField(blank=True, default="")
    ksef_sent_at = models.DateTimeField(null=True, blank=True)
    # SHA-256 wysłanego XML w Base64URL bez "=" (używany w linku weryfikacyjnym KOD I)
    ksef_xml_hash = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        db_table = "invoices"
        verbose_name = "Faktura"
        verbose_name_plural = "Faktury"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "invoice_number"], name="unique_user_invoice_number"
            )
        ]

    def fill_buyer_snapshot(self):
        # Migawka danych nabywcy z bieżących danych kontrahenta
        c = Contractor.all_objects.filter(pk=self.contractor_id).first()
        if c:
            self.buyer_name_snapshot = c.name
            self.buyer_nip_snapshot = c.nip
            apt = f"/{c.apartment_number}" if c.apartment_number else ""
            street_part = f"{c.street} {c.building_number}{apt}".strip()
            self.buyer_address_snapshot = (
                f"{street_part}, {c.postal_code} {c.city}".strip(", ")
            )

    def save(self, *args, **kwargs):
        # Automatyczne wypełnienie migawki nabywcy przy pierwszym zapisie faktury
        if self.contractor_id and not self.buyer_name_snapshot:
            self.fill_buyer_snapshot()
        super().save(*args, **kwargs)

    def recalculate_totals(self):
        totals = self.items.aggregate(
            net=Sum("net_value"),
            vat=Sum("vat_value"),
            gross=Sum("gross_value"),
        )
        self.total_net = totals["net"] or Decimal("0.00")
        self.total_vat = totals["vat"] or Decimal("0.00")
        self.total_gross = totals["gross"] or Decimal("0.00")
        self.save(update_fields=["total_net", "total_vat", "total_gross"])

    def __str__(self):
        number = self.invoice_number or "Szkic"
        return f"{number} - {self.buyer_name_snapshot or self.contractor.name}"


class InvoiceItem(models.Model):
    VAT_CHOICES = [
        (23, "23%"),
        (8, "8%"),
        (5, "5%"),
        (0, "0%"),
    ]

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="items"
    )
    name = models.CharField(max_length=255)
    quantity = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("1.00")
    )
    unit = models.CharField(max_length=20, default="szt.")
    unit_net_price = models.DecimalField(max_digits=12, decimal_places=2)
    vat_rate = models.IntegerField(choices=VAT_CHOICES, default=23)

    net_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    vat_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    gross_value = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )

    class Meta:
        db_table = "invoice_items"
        verbose_name = "Pozycja faktury"
        verbose_name_plural = "Pozycje faktury"

    def save(self, *args, **kwargs):
        # Zaokrąglenie księgowe ROUND_HALF_UP do 2 miejsc po przecinku
        qty = Decimal(str(self.quantity))
        price = Decimal(str(self.unit_net_price))
        rate = Decimal(str(self.vat_rate)) / Decimal("100")

        self.net_value = (qty * price).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        self.vat_value = (self.net_value * rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        self.gross_value = self.net_value + self.vat_value
        super().save(*args, **kwargs)
        self.invoice.recalculate_totals()

    def delete(self, *args, **kwargs):
        inv = self.invoice
        super().delete(*args, **kwargs)
        inv.recalculate_totals()

    def __str__(self):
        return f"{self.name} ({self.quantity} {self.unit})"


class Expense(SoftDeleteModel):
    CATEGORY_CHOICES = [
        ("hardware_software", "Sprzęt i oprogramowanie"),
        ("cloud_hosting", "Serwery i chmura"),
        ("accounting", "Księgowość i prawo"),
        ("office", "Biuro i eksploatacja"),
        ("transport", "Transport i paliwo"),
        ("other", "Inne wydatki"),
    ]
    VAT_CHOICES = [
        (23, "23%"),
        (8, "8%"),
        (5, "5%"),
        (0, "0%"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="expenses")
    contractor = models.ForeignKey(
        Contractor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="expenses",
    )
    title = models.CharField(max_length=255)
    category = models.CharField(
        max_length=50, choices=CATEGORY_CHOICES, default="other", db_index=True
    )
    expense_date = models.DateField(default=timezone.localdate, db_index=True)

    net_amount = models.DecimalField(max_digits=12, decimal_places=2)
    vat_rate = models.IntegerField(choices=VAT_CHOICES, default=23)
    vat_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    gross_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "expenses"
        verbose_name = "Wydatek"
        verbose_name_plural = "Wydatki"

    def save(self, *args, **kwargs):
        net = Decimal(str(self.net_amount))
        rate = Decimal(str(self.vat_rate)) / Decimal("100")
        self.vat_amount = (net * rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        self.gross_amount = net + self.vat_amount
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} ({self.gross_amount} PLN)"