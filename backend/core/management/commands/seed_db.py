import os
from datetime import date, timedelta
from decimal import Decimal

import requests
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from core.gus_service import GusBirService
from core.invoice_service import issue_invoice, mark_paid
from core.models import Contractor, Expense, Invoice, InvoiceItem, InvoiceSequence

SEED_USERNAMES = ["user_a", "user_b"]

# Prawdziwe NIP-y dużych podmiotów; dane pobierane z GUS BIR 1.1
CONTRACTOR_NIPS = [
    "5261040828",  # Główny Urząd Statystyczny
    "7740001454",  # ORLEN S.A.
    "5250007738",  # PKO Bank Polski S.A.
    "5260251049",  # PZU S.A.
    "6920000013",  # KGHM Polska Miedź S.A.
    "5252674798",  # Allegro.pl sp. z o.o.
    "7342867148",  # CD PROJEKT S.A.
    "5260250995",  # Orange Polska S.A.
    "5250007313",  # Poczta Polska S.A.
    "6770065406",  # Comarch S.A.
]

YEAR = 2026

# (miesiąc wystawienia, status, metoda płatności, pozycje: (nazwa, ilość, jednostka, cena netto, VAT))
INVOICE_TEMPLATES = [
    (1, "paid", "transfer", [
        ("Usługi programistyczne", "40", "godz.", "150.00", 23),
    ]),
    (2, "paid", "transfer", [
        ("Wdrożenie aplikacji webowej", "1", "usł.", "8500.00", 23),
        ("Szkolenie z obsługi systemu", "8", "godz.", "200.00", 23),
    ]),
    (3, "issued", "transfer", [
        ("Audyt bezpieczeństwa", "1", "usł.", "4200.00", 23),
        ("Raport z audytu", "1", "szt.", "600.00", 23),
        ("Konsultacje", "5", "godz.", "180.00", 23),
    ]),
    (4, "issued", "card", [
        ("Utrzymanie serwisu – abonament", "3", "mies.", "750.00", 23),
    ]),
    (5, "draft", "transfer", [
        ("Projekt graficzny interfejsu", "1", "usł.", "3200.00", 23),
        ("Książka – dokumentacja techniczna", "2", "szt.", "89.90", 5),
    ]),
]

# (tytuł, kategoria, miesiąc, kwota netto, VAT)
EXPENSE_TEMPLATES = [
    ("Laptop służbowy", "hardware_software", 1, "5200.00", 23),
    ("Hosting VPS – kwartał", "cloud_hosting", 2, "360.00", 23),
    ("Biuro rachunkowe", "accounting", 3, "400.00", 23),
    ("Artykuły biurowe", "office", 4, "145.50", 23),
    ("Paliwo", "transport", 5, "310.00", 23),
    ("Licencja IDE – rok", "hardware_software", 6, "890.00", 23),
    ("Bilet kolejowy na spotkanie z klientem", "transport", 7, "120.00", 8),
    ("Książka branżowa", "other", 8, "79.00", 5),
    ("Hosting VPS – kwartał", "cloud_hosting", 5, "360.00", 23),
    ("Hosting VPS – kwartał", "cloud_hosting", 8, "360.00", 23),
    ("Hosting VPS – kwartał", "cloud_hosting", 11, "360.00", 23),
    ("Biuro rachunkowe", "accounting", 6, "400.00", 23),
    ("Biuro rachunkowe", "accounting", 9, "400.00", 23),
    ("Biuro rachunkowe", "accounting", 12, "400.00", 23),
    ("Monitor 27\"", "hardware_software", 3, "1190.00", 23),
    ("Paliwo", "transport", 2, "285.40", 23),
    ("Paliwo", "transport", 10, "298.75", 23),
    ("Coworking – miesiąc", "office", 4, "650.00", 23),
    ("Szkolenie online", "other", 9, "499.00", 23),
    ("Telefon i internet", "office", 10, "120.00", 23),
]


class Command(BaseCommand):
    help = "Zasila bazę danymi testowymi (użytkownicy, kontrahenci z GUS, faktury, wydatki)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--flush",
            action="store_true",
            help="Usuwa dane użytkowników seeda (włącznie z miękko usuniętymi) przed zasileniem.",
        )

    def handle(self, *args, **options):
        if options["flush"]:
            self._flush()

        users = self._seed_users()
        self._seed_contractors(users)
        for user in users:
            self._seed_invoices(user)
            self._seed_expenses(user)
        self._print_summary(users)

    def _flush(self):
        users = User.objects.filter(username__in=SEED_USERNAMES)
        with transaction.atomic():
            # Kolejność ważna: Invoice.contractor ma on_delete=PROTECT
            InvoiceItem.objects.filter(invoice__user__in=users).delete()
            Invoice.all_objects.filter(user__in=users).delete()
            Expense.all_objects.filter(user__in=users).delete()
            Contractor.all_objects.filter(user__in=users).delete()
            # Po usunięciu wszystkich faktur numeracja startuje od nowa
            InvoiceSequence.objects.filter(user__in=users).delete()
        self.stdout.write(self.style.WARNING("Usunięto dane użytkowników seeda."))

    def _seed_users(self):
        password = os.environ.get("SEED_USER_PASSWORD")
        if not password:
            self.stdout.write(
                "Brak SEED_USER_PASSWORD – nowi użytkownicy dostaną hasło nieużywalne "
                "(logowanie niemożliwe do czasu ustawienia hasła)."
            )

        users = []
        for username in SEED_USERNAMES:
            user, created = User.objects.get_or_create(username=username)
            if created:
                if password:
                    user.set_password(password)
                else:
                    user.set_unusable_password()
                user.save()
                self.stdout.write(f"Utworzono użytkownika {username}.")
            users.append(user)
        return users

    def _seed_contractors(self, users):
        gus = GusBirService()
        for i, nip in enumerate(CONTRACTOR_NIPS):
            user = users[i % len(users)]
            if Contractor.all_objects.filter(user=user, nip=nip).exists():
                continue
            try:
                data = gus.fetch_by_nip(nip)
            except (ValueError, LookupError, RuntimeError, requests.RequestException) as e:
                self.stdout.write(self.style.WARNING(f"Pominięto NIP {nip}: {e}"))
                continue
            if not data.get("postal_code") or not data.get("city"):
                self.stdout.write(self.style.WARNING(f"Pominięto NIP {nip}: niepełny adres z GUS."))
                continue
            Contractor.objects.create(user=user, **data)
            self.stdout.write(f"Dodano kontrahenta {data['name']} ({user.username}).")

    def _seed_invoices(self, user):
        contractors = list(Contractor.objects.filter(user=user).order_by("id"))
        if not contractors:
            self.stdout.write(
                self.style.WARNING(f"{user.username}: brak kontrahentów – pominięto faktury.")
            )
            return

        for n, (month, status, payment_method, items) in enumerate(INVOICE_TEMPLATES, start=1):
            issue_date = date(YEAR, month, 10)
            # Szkic nie ma numeru, więc idempotentność po dacie wystawienia (unikalnej we wzorach)
            if Invoice.all_objects.filter(user=user, issue_date=issue_date).exists():
                continue
            with transaction.atomic():
                invoice = Invoice.objects.create(
                    user=user,
                    contractor=contractors[(n - 1) % len(contractors)],
                    issue_date=issue_date,
                    sale_date=issue_date,
                    due_date=issue_date + timedelta(days=14),
                    payment_method=payment_method,
                )
                for name, qty, unit, price, vat in items:
                    InvoiceItem.objects.create(
                        invoice=invoice,
                        name=name,
                        quantity=Decimal(qty),
                        unit=unit,
                        unit_net_price=Decimal(price),
                        vat_rate=vat,
                    )
                # Numer i status wyłącznie przez serwis (draft -> issued -> paid)
                if status in ("issued", "paid"):
                    invoice = issue_invoice(invoice)
                if status == "paid":
                    mark_paid(invoice)

    def _seed_expenses(self, user):
        contractors = list(Contractor.objects.filter(user=user).order_by("id"))
        for i, (title, category, month, net, vat) in enumerate(EXPENSE_TEMPLATES):
            Expense.all_objects.get_or_create(
                user=user,
                title=title,
                expense_date=date(YEAR, month, 15),
                defaults={
                    "category": category,
                    "net_amount": Decimal(net),
                    "vat_rate": vat,
                    # Co drugi wydatek bez kontrahenta (pole opcjonalne)
                    "contractor": contractors[i % len(contractors)] if contractors and i % 2 == 0 else None,
                },
            )

    def _print_summary(self, users):
        self.stdout.write(self.style.SUCCESS("Podsumowanie:"))
        for user in users:
            self.stdout.write(
                f"  {user.username}: "
                f"kontrahenci={Contractor.objects.filter(user=user).count()}, "
                f"faktury={Invoice.objects.filter(user=user).count()}, "
                f"pozycje={InvoiceItem.objects.filter(invoice__user=user).count()}, "
                f"wydatki={Expense.objects.filter(user=user).count()}"
            )
