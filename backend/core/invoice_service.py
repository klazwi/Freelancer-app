from django.contrib.auth.models import User
from django.db import transaction

from .models import Invoice, InvoiceSequence


class InvalidInvoiceTransition(Exception):
    """Niedozwolona zmiana statusu faktury."""


def next_invoice_number(user, issue_date):
    with transaction.atomic():
        # Blokada wiersza użytkownika (zawsze istnieje) szereguje numerację tego użytkownika.
        # Bez niej równoległe utworzenie pierwszego wiersza sekwencji kończy się
        # zakleszczeniem InnoDB na indeksie unikalnym (user, year).
        User.objects.select_for_update().only("pk").get(pk=user.pk)
        seq, _ = InvoiceSequence.objects.select_for_update().get_or_create(
            user=user, year=issue_date.year
        )
        seq.last_number += 1
        seq.save(update_fields=["last_number"])
        return f"FV/{seq.year}/{seq.last_number:03d}"


def issue_invoice(invoice):
    with transaction.atomic():
        invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if invoice.status != "draft":
            raise InvalidInvoiceTransition("Wystawić można tylko fakturę w stanie szkicu.")
        if not invoice.items.exists():
            raise InvalidInvoiceTransition("Nie można wystawić faktury bez pozycji.")

        invoice.invoice_number = next_invoice_number(invoice.user, invoice.issue_date)
        invoice.status = "issued"
        invoice.fill_buyer_snapshot()
        invoice.save()
        invoice.recalculate_totals()
    return invoice


def mark_paid(invoice):
    with transaction.atomic():
        invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if invoice.status != "issued":
            raise InvalidInvoiceTransition("Jako opłaconą można oznaczyć tylko wystawioną fakturę.")
        invoice.status = "paid"
        invoice.save(update_fields=["status", "updated_at"])
    return invoice
