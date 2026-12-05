"""Generowanie faktury w strukturze logicznej FA(3) (KSeF 2.0) i jej walidacja względem XSD MF."""

import io
from datetime import timezone as dt_timezone
from decimal import Decimal
from pathlib import Path

import xmlschema
from django.template.loader import render_to_string
from django.utils import timezone

from .models import SellerProfile
from .pdf_service import vat_summary

# Oficjalne schematy MF: schemat.xsd z crd.gov.pl/wzor/2025/06/25/13775/ wraz z importami
KSEF_DIR = Path(__file__).resolve().parent / "ksef"
_REMOTE_SCHEMA_PREFIX = "http://crd.gov.pl/xml/schematy/dziedzinowe/mf/2022/01/05/eD/DefinicjeTypy/"
SYSTEM_INFO = "Panel Finansowy"

# Stawka VAT pozycji → (pole sumy netto, pole sumy VAT) w elemencie Fa
RATE_FIELDS = {
    23: ("P_13_1", "P_14_1"),
    8: ("P_13_2", "P_14_2"),
    5: ("P_13_3", "P_14_3"),
    # FA(3) rozróżnia stawki 0%: krajowa ("0 KR") trafia do P_13_6_1 i nie ma kwoty podatku
    0: ("P_13_6_1", None),
}
# Wartość P_12 (TStawkaPodatku) dla stawek z modelu InvoiceItem
P12_VALUES = {23: "23", 8: "8", 5: "5", 0: "0 KR"}
# Invoice.payment_method → TFormaPlatnosci (1 gotówka, 2 karta, 6 przelew)
PAYMENT_FORMS = {"cash": "1", "card": "2", "transfer": "6"}


class Fa3Error(Exception):
    """Faktury nie da się zapisać w FA(3) (brak danych albo XML niezgodny ze schematem)."""


def _map_remote_schema(uri):
    # Importy w schemat.xsd wskazują na crd.gov.pl – walidacja korzysta z lokalnych kopii (bez sieci)
    if uri.startswith(_REMOTE_SCHEMA_PREFIX):
        return (KSEF_DIR / uri[len(_REMOTE_SCHEMA_PREFIX):]).as_uri()
    return uri


# Schemat ładowany raz, przy imporcie modułu
FA3_SCHEMA = xmlschema.XMLSchema(str(KSEF_DIR / "schemat.xsd"), uri_mapper=_map_remote_schema)


def money(value):
    return f"{Decimal(value).quantize(Decimal('0.01'))}"


def split_address(address):
    # "Prosta 1/2, 00-001 Warszawa" → ("Prosta 1/2", "00-001 Warszawa")
    street, sep, city = address.rpartition(", ")
    return (street, city) if sep and street else (address, "")


def rate_totals(invoice):
    """Pary (pole FA(3), kwota) dla sum per stawka – na bazie vat_summary z PDF."""
    by_rate = {row["rate"]: row for row in vat_summary(invoice)}
    fields = []
    for rate, (net_field, vat_field) in RATE_FIELDS.items():
        row = by_rate.pop(rate, None)
        if row is None:
            continue
        fields.append((net_field, money(row["net"])))
        if vat_field:
            fields.append((vat_field, money(row["vat"])))
    if by_rate:
        raise Fa3Error(f"Nieobsługiwana stawka VAT: {', '.join(map(str, by_rate))}%.")
    return fields


def build_context(invoice, seller):
    seller_street = f"{seller.street} {seller.building_number}".strip()
    if seller.apartment_number:
        seller_street += f"/{seller.apartment_number}"
    seller_city = f"{seller.postal_code} {seller.city}".strip()
    rows = [
        {
            "name": item.name,
            "unit": item.unit,
            "quantity": f"{item.quantity.normalize():f}",
            "unit_net_price": money(item.unit_net_price),
            "net_value": money(item.net_value),
            "vat_rate": P12_VALUES[item.vat_rate],
        }
        for item in invoice.items.all().order_by("id")
    ]
    return {
        "invoice": invoice,
        "seller": seller,
        "seller_address": (seller_street or seller_city, seller_city if seller_street else ""),
        "buyer_address": split_address(invoice.buyer_address_snapshot),
        "created_at": timezone.now().astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "system_info": SYSTEM_INFO,
        # P_6 wypełnia się tylko, gdy data sprzedaży różni się od daty wystawienia
        "sale_date": invoice.sale_date if invoice.sale_date != invoice.issue_date else None,
        "totals": rate_totals(invoice),
        "total_gross": money(invoice.total_gross),
        "rows": rows,
        "payment_form": PAYMENT_FORMS[invoice.payment_method],
        "bank_account": seller.bank_account.removeprefix("PL") if invoice.payment_method == "transfer" else "",
    }


def validate_fa3(xml):
    """Waliduje XML względem XSD FA(3); błąd → Fa3Error z nazwą pola."""
    error = next(FA3_SCHEMA.iter_errors(io.BytesIO(xml)), None)
    if error is not None:
        field = error.path.rsplit("/", 1)[-1].split(":")[-1].split("}")[-1] if error.path else "Faktura"
        raise Fa3Error(f"XML FA(3) niezgodny ze schematem – pole {field}: {error.reason or error.message}")


def build_fa3_xml(invoice) -> bytes:
    """Renderuje fakturę do FA(3) i zawsze waliduje wynik względem oficjalnego XSD."""
    if invoice.status not in ("issued", "paid") or not invoice.invoice_number:
        raise Fa3Error("Do KSeF można wysłać tylko wystawioną fakturę.")
    seller = SellerProfile.objects.filter(user_id=invoice.user_id).first()
    if seller is None:
        raise Fa3Error("Uzupełnij dane sprzedawcy w sekcji „O mnie”, aby wysłać fakturę do KSeF.")
    xml = render_to_string("ksef/fa3.xml", build_context(invoice, seller)).encode("utf-8")
    validate_fa3(xml)
    return xml
