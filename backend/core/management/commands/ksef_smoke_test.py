"""Ręczny test na prawdziwym KSeF TEST (MF): wysyła jedną wystawioną fakturę i wypisuje numer KSeF.

Nie jest uruchamiany w testach automatycznych. Wymaga KSEF_ENABLED=True, KSEF_ENV=test
i KSEF_NIP równego NIP-owi sprzedawcy z profilu. W środowisku testowym używaj wyłącznie
danych fikcyjnych/zanonimizowanych.

Środowisko TEST jest wspólne dla wszystkich: popularne „testowe” NIP-y (np. 1234563218)
mają już faktury o numerach FV/RRRR/NNN, więc KSeF odrzuci je jako duplikat (kod 440).
Użyj losowego, fikcyjnego NIP-u z poprawną sumą kontrolną.

Zmienne można podać tylko dla jednego uruchomienia, bez edycji .env:

    docker compose exec -e KSEF_ENABLED=True -e KSEF_NIP=<NIP> backend python manage.py ksef_smoke_test <id>

    docker compose exec backend python manage.py ksef_smoke_test <invoice_id>
"""

from django.core.management.base import BaseCommand, CommandError

from core import ksef_service
from core.models import Invoice


class Command(BaseCommand):
    help = "Wysyła jedną wystawioną fakturę do KSeF (środowisko testowe MF) i wypisuje numer KSeF."

    def add_arguments(self, parser):
        parser.add_argument("invoice_id", type=int)

    def handle(self, *args, invoice_id, **options):
        invoice = Invoice.objects.filter(pk=invoice_id).first()
        if invoice is None:
            raise CommandError(f"Nie znaleziono faktury o id={invoice_id}.")

        self.stdout.write(f"Wysyłanie faktury {invoice.invoice_number} do KSeF TEST…")
        try:
            invoice = ksef_service.send_invoice(invoice)
        except (ksef_service.KsefError, ksef_service.KsefConnectionError) as e:
            raise CommandError(str(e)) from e

        self.stdout.write(self.style.SUCCESS(f"Faktura przyjęta. Numer KSeF: {invoice.ksef_number}"))
        self.stdout.write(f"Skrót XML (SHA-256, Base64URL): {invoice.ksef_xml_hash}")
        self.stdout.write(f"Link weryfikacyjny (KOD I): {ksef_service.verification_url(invoice)}")
