import base64
import io
from decimal import Decimal

from django.template.loader import render_to_string

from .models import SellerProfile

PDF_STATUSES = ("issued", "paid")


class InvoicePdfError(Exception):
    """Faktury nie można wydrukować (szkic albo brak danych sprzedawcy)."""


# --- Kwota słownie ---------------------------------------------------------------

_UNITS = ["", "jeden", "dwa", "trzy", "cztery", "pięć", "sześć", "siedem", "osiem", "dziewięć"]
_TEENS = [
    "dziesięć", "jedenaście", "dwanaście", "trzynaście", "czternaście", "piętnaście",
    "szesnaście", "siedemnaście", "osiemnaście", "dziewiętnaście",
]
_TENS = [
    "", "", "dwadzieścia", "trzydzieści", "czterdzieści", "pięćdziesiąt",
    "sześćdziesiąt", "siedemdziesiąt", "osiemdziesiąt", "dziewięćdziesiąt",
]
_HUNDREDS = [
    "", "sto", "dwieście", "trzysta", "czterysta", "pięćset",
    "sześćset", "siedemset", "osiemset", "dziewięćset",
]
# Formy: (1, 2–4, 5+) – np. tysiąc / tysiące / tysięcy
_GROUPS = [
    ("", "", ""),
    ("tysiąc", "tysiące", "tysięcy"),
    ("milion", "miliony", "milionów"),
    ("miliard", "miliardy", "miliardów"),
]


def _plural(n, forms):
    if n == 1:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


def _hundreds_to_words(n):
    words = [_HUNDREDS[n // 100]]
    rest = n % 100
    if 10 <= rest < 20:
        words.append(_TEENS[rest - 10])
    else:
        words += [_TENS[rest // 10], _UNITS[rest % 10]]
    return [w for w in words if w]


def int_to_words(n):
    if n == 0:
        return "zero"
    words, group = [], 0
    while n > 0:
        chunk = n % 1000
        if chunk:
            # "tysiąc", a nie "jeden tysiąc"
            chunk_words = [] if (chunk == 1 and group > 0) else _hundreds_to_words(chunk)
            if group:
                chunk_words.append(_plural(chunk, _GROUPS[group]))
            words = chunk_words + words
        n //= 1000
        group += 1
    return " ".join(words)


def amount_in_words(amount):
    """Np. Decimal("1234.50") -> "jeden tysiąc ... złote 50/100"."""
    amount = Decimal(amount).quantize(Decimal("0.01"))
    zl = int(amount)
    gr = int((amount - zl) * 100)
    currency = _plural(zl, ("złoty", "złote", "złotych"))
    return f"{int_to_words(zl)} {currency} {gr:02d}/100"


# --- Generowanie PDF ---------------------------------------------------------------

def vat_summary(invoice):
    """Sumy netto/VAT/brutto per stawka VAT (wymagane na fakturze)."""
    rates = {}
    for item in invoice.items.all():
        row = rates.setdefault(item.vat_rate, {"rate": item.vat_rate, "net": Decimal("0.00"),
                                               "vat": Decimal("0.00"), "gross": Decimal("0.00")})
        row["net"] += item.net_value
        row["vat"] += item.vat_value
        row["gross"] += item.gross_value
    return sorted(rates.values(), key=lambda r: -r["rate"])


def format_bank_account(number):
    # 61109010140000071219812874 -> 61 1090 1014 0000 0712 1981 2874
    prefix, digits = (number[:2], number[2:]) if number.startswith("PL") else ("", number)
    groups = [digits[:2]] + [digits[i:i + 4] for i in range(2, len(digits), 4)]
    return " ".join(filter(None, [prefix] + groups))


def qr_data_uri(text):
    """Kod QR jako PNG osadzony w HTML (data URI) – WeasyPrint nie pobiera nic z sieci."""
    import qrcode

    buffer = io.BytesIO()
    qrcode.make(text, border=2).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def ksef_context(invoice):
    # KOD I (weryfikacja faktury w KSeF) tylko dla faktur przyjętych przez KSeF
    if invoice.ksef_status != "accepted" or not invoice.ksef_number:
        return {}
    from .ksef_service import verification_url

    url = verification_url(invoice)
    return {"ksef_url": url, "ksef_qr": qr_data_uri(url)}


def build_context(invoice):
    if invoice.status not in PDF_STATUSES:
        raise InvoicePdfError("PDF można wygenerować tylko dla faktury wystawionej lub opłaconej.")
    seller = SellerProfile.objects.filter(user_id=invoice.user_id).first()
    if seller is None:
        raise InvoicePdfError("Uzupełnij dane sprzedawcy w sekcji „O mnie”, aby wygenerować PDF.")
    return {
        "invoice": invoice,
        "seller": seller,
        "bank_account": format_bank_account(seller.bank_account) if seller.bank_account else "",
        "items": invoice.items.all(),
        "vat_rows": vat_summary(invoice),
        "amount_words": amount_in_words(invoice.total_gross),
        "payment_method": invoice.get_payment_method_display(),
        "status": invoice.get_status_display(),
        **ksef_context(invoice),
    }


def render_invoice_pdf(invoice):
    # Import lokalny: WeasyPrint ładuje biblioteki systemowe (Pango) dopiero przy generowaniu
    from weasyprint import HTML

    html = render_to_string("invoices/invoice_pdf.html", build_context(invoice))
    return HTML(string=html).write_pdf()


def pdf_filename(invoice):
    # FV/2026/001 -> FV_2026_001.pdf
    return f"{invoice.invoice_number.replace('/', '_')}.pdf"
