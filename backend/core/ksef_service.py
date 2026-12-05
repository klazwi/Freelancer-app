"""Wysyłka faktur do KSeF 2.0 (wyłącznie środowisko TESTOWE MF) przez bibliotekę ksef2."""

import base64
import hashlib
import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .fa3_service import Fa3Error, build_fa3_xml
from .models import Invoice, SellerProfile

logger = logging.getLogger(__name__)

SEND_TIMEOUT = 60.0
QR_BASE_URL = "https://qr-test.ksef.mf.gov.pl/invoice"


class KsefError(Exception):
    """Faktury nie można wysłać (błąd po naszej stronie) → HTTP 400."""


class KsefDisabledError(KsefError):
    """Integracja wyłączona w konfiguracji (KSEF_ENABLED=False) → HTTP 503."""


class KsefRejectedError(KsefError):
    """KSeF przetworzył fakturę i ją odrzucił; status zapisany jako "rejected" → HTTP 400."""


class KsefConnectionError(Exception):
    """Brak połączenia, timeout albo błąd usługi KSeF; status faktury bez zmian → HTTP 502."""


def xml_hash(xml: bytes) -> str:
    """SHA-256 w Base64URL bez "=" – wyróżnik pliku faktury używany w linku KOD I."""
    return base64.urlsafe_b64encode(hashlib.sha256(xml).digest()).rstrip(b"=").decode()


def verification_url(invoice) -> str:
    """Link KOD I: /invoice/{NIP sprzedawcy}/{P_1 jako DD-MM-RRRR}/{skrót}."""
    seller = SellerProfile.objects.get(user_id=invoice.user_id)
    return f"{QR_BASE_URL}/{seller.nip}/{invoice.issue_date:%d-%m-%Y}/{invoice.ksef_xml_hash}"


def _check_can_send(invoice):
    if not settings.KSEF_ENABLED:
        raise KsefDisabledError("Integracja z KSeF jest wyłączona (KSEF_ENABLED=False).")
    if invoice.status not in ("issued", "paid"):
        raise KsefError("Do KSeF można wysłać tylko wystawioną fakturę.")
    if invoice.ksef_status == "accepted":
        raise KsefError(f"Faktura została już przyjęta przez KSeF (numer {invoice.ksef_number}).")
    seller = SellerProfile.objects.filter(user_id=invoice.user_id).first()
    if seller is None:
        raise KsefError("Uzupełnij dane sprzedawcy w sekcji „O mnie”, aby wysłać fakturę do KSeF.")
    if seller.nip != settings.KSEF_NIP:
        raise KsefError(
            f"NIP sprzedawcy z profilu ({seller.nip}) różni się od NIP-u skonfigurowanego dla KSeF "
            f"(KSEF_NIP={settings.KSEF_NIP or 'brak'}). KSeF odrzuciłby fakturę z powodu braku uprawnień."
        )


def _submit(xml: bytes):
    """Uwierzytelnienie certyfikatem testowym, sesja online FA(3), wysyłka i oczekiwanie na wynik."""
    # Import lokalny: ksef2 jest potrzebny tylko przy faktycznej wysyłce
    from ksef2 import Client, Environment, FormSchema

    with Client(Environment.TEST) as client:
        auth = client.authentication.with_test_certificate(nip=settings.KSEF_NIP)
        with auth.online_session(form_code=FormSchema.FA3) as session:
            logger.info("KSeF: otwarto sesję online %s", session.reference_number)
            status = session.send_invoice(xml).wait(timeout=SEND_TIMEOUT)
    return status


def send_invoice(invoice):
    """Wysyła wystawioną fakturę do KSeF TEST i zapisuje wynik w modelu."""
    from ksef2 import KSeFException, KSeFInvoiceRejectedError

    _check_can_send(invoice)
    try:
        xml = build_fa3_xml(invoice)
    except Fa3Error as e:
        raise KsefError(str(e)) from e
    digest = xml_hash(xml)

    try:
        status = _submit(xml)
    except KSeFInvoiceRejectedError as e:
        details = "; ".join(e.details)
        message = f"{e.invoice_status_code}: {e.description}" + (f" – {details}" if details else "")
        logger.warning("KSeF odrzucił fakturę %s: %s", invoice.invoice_number, message)
        _save_result(invoice, ksef_status="rejected", ksef_error=message, ksef_xml_hash=digest)
        raise KsefRejectedError(message) from e
    except KSeFException as e:
        # Sieć, timeout, błąd uwierzytelnienia lub API – stan faktury pozostaje bez zmian
        logger.error("Błąd komunikacji z KSeF dla faktury %s: %s", invoice.invoice_number, e.__class__.__name__)
        raise KsefConnectionError("Usługa KSeF jest niedostępna. Spróbuj ponownie później.") from e

    logger.info("KSeF przyjął fakturę %s, numer KSeF %s", invoice.invoice_number, status.ksef_number)
    return _save_result(
        invoice, ksef_status="accepted", ksef_number=status.ksef_number, ksef_error="", ksef_xml_hash=digest
    )


def _save_result(invoice, **fields):
    # Zapis tylko pól KSeF (bez numeracji i blokad wystawiania) – faktura pozostaje niezmienna
    fields["ksef_sent_at"] = fields["updated_at"] = timezone.now()
    with transaction.atomic():
        Invoice.objects.filter(pk=invoice.pk).update(**fields)
    for name, value in fields.items():
        setattr(invoice, name, value)
    return invoice
