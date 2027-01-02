import threading
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

import requests
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from . import tax_config
from .invoice_service import issue_invoice, mark_paid
from .models import Contractor, Expense, Invoice, InvoiceItem, SellerProfile
from .pdf_service import amount_in_words, build_context
from .tax_service import estimate_tax


def make_contractor(user, nip="5261040828"):
    return Contractor.objects.create(
        user=user, nip=nip, name=f"Firma {user.username}", street="Prosta",
        building_number="1", postal_code="00-001", city="Warszawa",
    )


def make_draft(user, contractor, items=(("Usługa", "1", "100.00", 23),), issue_date=date(2026, 3, 1)):
    invoice = Invoice.objects.create(
        user=user, contractor=contractor, issue_date=issue_date,
        sale_date=issue_date, due_date=issue_date + timedelta(days=14),
    )
    for name, qty, price, vat in items:
        InvoiceItem.objects.create(
            invoice=invoice, name=name, quantity=Decimal(qty),
            unit_net_price=Decimal(price), vat_rate=vat,
        )
    return invoice


class InvoiceNumberingConcurrencyTests(TransactionTestCase):
    def test_parallel_issue_gives_unique_continuous_numbers(self):
        user = User.objects.create_user("concurrent")
        contractor = make_contractor(user)
        ids = [make_draft(user, contractor).pk for _ in range(10)]

        barrier = threading.Barrier(len(ids))
        errors = []

        def worker(pk):
            try:
                barrier.wait()
                issue_invoice(Invoice.objects.get(pk=pk))
            except Exception as e:  # noqa: BLE001 – zbieramy wszystko do asercji
                errors.append(e)
            finally:
                connection.close()

        threads = [threading.Thread(target=worker, args=(pk,)) for pk in ids]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        numbers = sorted(Invoice.objects.filter(user=user).values_list("invoice_number", flat=True))
        self.assertEqual(numbers, [f"FV/2026/{i:03d}" for i in range(1, 11)])


class ApiTestCase(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user("a")
        self.user_b = User.objects.create_user("b")
        self.contractor_a = make_contractor(self.user_a)
        self.contractor_b = make_contractor(self.user_b, nip="7740001454")
        self.client_a = APIClient()
        self.client_a.force_authenticate(self.user_a)
        self.client_b = APIClient()
        self.client_b.force_authenticate(self.user_b)

    def create_invoice(self, client=None, contractor=None, items=None):
        payload = {
            "contractor": (contractor or self.contractor_a).pk,
            "issue_date": "2026-03-01",
            "sale_date": "2026-03-01",
            "due_date": "2026-03-15",
            "items": items if items is not None else [
                {"name": "Usługa", "quantity": "1", "unit_net_price": "100.00", "vat_rate": 23},
            ],
        }
        return (client or self.client_a).post("/api/invoices/", payload, format="json")


class TenantIsolationTests(ApiTestCase):
    def test_user_b_gets_404_on_invoice_of_user_a(self):
        invoice_id = self.create_invoice().data["id"]
        url = f"/api/invoices/{invoice_id}/"

        self.assertEqual(self.client_b.get(url).status_code, 404)
        self.assertEqual(self.client_b.patch(url, {"notes": "x"}, format="json").status_code, 404)
        self.assertEqual(self.client_b.delete(url).status_code, 404)
        self.assertEqual(self.client_b.post(f"{url}issue/").status_code, 404)
        self.assertEqual(self.client_b.get("/api/invoices/").data["count"], 0)

    def test_contractor_must_belong_to_user(self):
        res = self.create_invoice(contractor=self.contractor_b)
        self.assertEqual(res.status_code, 400)
        self.assertIn("contractor", res.data)
        self.assertEqual(Invoice.all_objects.count(), 0)


class VatRoundingTests(ApiTestCase):
    def test_item_and_invoice_totals_round_half_up(self):
        items = [
            {"name": f"VAT {rate}", "quantity": "3", "unit_net_price": "33.33", "vat_rate": rate}
            for rate in (23, 8, 5, 0)
        ]
        # 0.50 × 5% = 0.025 → ROUND_HALF_UP 0.03 (HALF_EVEN dałoby 0.02)
        items.append({"name": "Połówka", "quantity": "1", "unit_net_price": "0.50", "vat_rate": 5})
        res = self.create_invoice(items=items)
        self.assertEqual(res.status_code, 201, res.data)

        by_name = {i["name"]: i for i in res.data["items"]}
        expected = {
            "VAT 23": ("99.99", "23.00", "122.99"),  # 22.9977
            "VAT 8": ("99.99", "8.00", "107.99"),    # 7.9992
            "VAT 5": ("99.99", "5.00", "104.99"),    # 4.9995
            "VAT 0": ("99.99", "0.00", "99.99"),
            "Połówka": ("0.50", "0.03", "0.53"),
        }
        for name, (net, vat, gross) in expected.items():
            item = by_name[name]
            self.assertEqual(
                (item["net_value"], item["vat_value"], item["gross_value"]), (net, vat, gross), name
            )

        self.assertEqual(res.data["total_net"], "400.46")
        self.assertEqual(res.data["total_vat"], "36.03")
        self.assertEqual(res.data["total_gross"], "436.49")
        invoice = Invoice.objects.get(pk=res.data["id"])
        self.assertIsInstance(invoice.total_gross, Decimal)
        self.assertEqual(invoice.total_gross, Decimal("436.49"))


class InvoiceLifecycleTests(ApiTestCase):
    def test_new_invoice_is_draft_without_number(self):
        res = self.create_invoice()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["status"], "draft")
        self.assertIsNone(res.data["invoice_number"])

    def test_read_only_fields_are_ignored_on_create(self):
        res = self.client_a.post("/api/invoices/", {
            "contractor": self.contractor_a.pk, "due_date": "2026-03-15",
            "status": "paid", "invoice_number": "FV/1999/999", "total_gross": "1.00",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["status"], "draft")
        self.assertIsNone(res.data["invoice_number"])
        self.assertEqual(res.data["total_gross"], "0.00")

    def test_draft_can_be_edited_and_items_replaced(self):
        url = f"/api/invoices/{self.create_invoice().data['id']}/"
        res = self.client_a.patch(url, {
            "notes": "Zmieniona",
            "items": [{"name": "Nowa", "quantity": "2", "unit_net_price": "50.00", "vat_rate": 8}],
        }, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(len(res.data["items"]), 1)
        self.assertEqual(res.data["total_gross"], "108.00")

    def test_full_lifecycle_and_forbidden_transitions(self):
        invoice_id = self.create_invoice().data["id"]
        url = f"/api/invoices/{invoice_id}/"

        # draft -> paid niedozwolone
        self.assertEqual(self.client_a.post(f"{url}mark-paid/").status_code, 400)

        res = self.client_a.post(f"{url}issue/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["status"], "issued")
        self.assertEqual(res.data["invoice_number"], "FV/2026/001")
        self.assertEqual(res.data["buyer_name_snapshot"], "Firma a")

        # ponowne wystawienie niedozwolone
        res = self.client_a.post(f"{url}issue/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("detail", res.data)

        res = self.client_a.post(f"{url}mark-paid/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "paid")

        # paid -> paid i paid -> issued niedozwolone
        self.assertEqual(self.client_a.post(f"{url}mark-paid/").status_code, 400)
        self.assertEqual(self.client_a.post(f"{url}issue/").status_code, 400)

    def test_issued_invoice_is_locked(self):
        invoice_id = self.create_invoice().data["id"]
        url = f"/api/invoices/{invoice_id}/"
        self.client_a.post(f"{url}issue/")

        res = self.client_a.patch(url, {"notes": "Próba zmiany"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("szkicu", str(res.data))

        res = self.client_a.patch(url, {"items": []}, format="json")
        self.assertEqual(res.status_code, 400)

        self.assertEqual(self.client_a.delete(url).status_code, 400)
        invoice = Invoice.objects.get(pk=invoice_id)
        self.assertEqual(invoice.notes, "")
        self.assertEqual(invoice.items.count(), 1)

    def test_snapshot_refreshed_on_issue(self):
        invoice_id = self.create_invoice().data["id"]
        self.contractor_a.name = "Nowa nazwa"
        self.contractor_a.save()
        res = self.client_a.post(f"/api/invoices/{invoice_id}/issue/")
        self.assertEqual(res.data["buyer_name_snapshot"], "Nowa nazwa")

    def test_cannot_issue_without_items(self):
        invoice_id = self.create_invoice(items=[]).data["id"]
        res = self.client_a.post(f"/api/invoices/{invoice_id}/issue/")
        self.assertEqual(res.status_code, 400)

    def test_draft_delete_is_soft(self):
        invoice_id = self.create_invoice().data["id"]
        self.assertEqual(self.client_a.delete(f"/api/invoices/{invoice_id}/").status_code, 204)
        self.assertTrue(Invoice.all_objects.get(pk=invoice_id).is_deleted)

    def test_numbering_is_continuous_per_user_and_year(self):
        for _ in range(2):
            self.client_a.post(f"/api/invoices/{self.create_invoice().data['id']}/issue/")
        res = self.client_b.post(
            f"/api/invoices/{self.create_invoice(self.client_b, self.contractor_b).data['id']}/issue/"
        )
        numbers_a = sorted(Invoice.objects.filter(user=self.user_a).values_list("invoice_number", flat=True))
        self.assertEqual(numbers_a, ["FV/2026/001", "FV/2026/002"])
        self.assertEqual(res.data["invoice_number"], "FV/2026/001")


def make_seller_profile(user):
    return SellerProfile.objects.create(
        user=user, name="Jan Kowalski IT", nip="5260250274", street="Długa",
        building_number="5", apartment_number="2", postal_code="00-950", city="Warszawa",
        bank_account="61109010140000071219812874", email="jan@example.com",
    )


class InvoicePdfTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        make_seller_profile(self.user_a)
        self.invoice_id = self.create_invoice().data["id"]
        self.url = f"/api/invoices/{self.invoice_id}/pdf/"

    def issue(self):
        self.assertEqual(self.client_a.post(f"/api/invoices/{self.invoice_id}/issue/").status_code, 200)

    def test_owner_gets_pdf_for_issued_invoice(self):
        self.issue()
        res = self.client_a.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "application/pdf")
        self.assertTrue(res.content.startswith(b"%PDF"))
        self.assertIn("FV_2026_001.pdf", res["Content-Disposition"])

    def test_paid_invoice_also_has_pdf(self):
        self.issue()
        self.client_a.post(f"/api/invoices/{self.invoice_id}/mark-paid/")
        self.assertTrue(self.client_a.get(self.url).content.startswith(b"%PDF"))

    def test_other_user_gets_404(self):
        self.issue()
        self.assertEqual(self.client_b.get(self.url).status_code, 404)

    def test_draft_has_no_pdf(self):
        res = self.client_a.get(self.url)
        self.assertEqual(res.status_code, 400)
        self.assertIn("wystawionej", res.data["detail"])

    def test_pdf_requires_seller_profile(self):
        self.issue()
        SellerProfile.objects.filter(user=self.user_a).delete()
        res = self.client_a.get(self.url)
        self.assertEqual(res.status_code, 400)
        self.assertIn("sprzedawcy", res.data["detail"])

    def test_context_sums_per_vat_rate(self):
        res = self.create_invoice(items=[
            {"name": "A", "quantity": "1", "unit_net_price": "100.00", "vat_rate": 23},
            {"name": "B", "quantity": "2", "unit_net_price": "50.00", "vat_rate": 23},
            {"name": "C", "quantity": "1", "unit_net_price": "10.00", "vat_rate": 8},
        ])
        invoice = issue_invoice(Invoice.objects.get(pk=res.data["id"]))
        rows = {r["rate"]: (r["net"], r["vat"]) for r in build_context(invoice)["vat_rows"]}
        self.assertEqual(rows, {23: (Decimal("200.00"), Decimal("46.00")), 8: (Decimal("10.00"), Decimal("0.80"))})


class AmountInWordsTests(TestCase):
    def test_polish_words_and_plural_forms(self):
        self.assertEqual(amount_in_words(Decimal("1.00")), "jeden złoty 00/100")
        self.assertEqual(amount_in_words(Decimal("22.05")), "dwadzieścia dwa złote 05/100")
        self.assertEqual(amount_in_words(Decimal("12.00")), "dwanaście złotych 00/100")
        self.assertEqual(
            amount_in_words(Decimal("1234.56")),
            "tysiąc dwieście trzydzieści cztery złote 56/100",
        )
        self.assertEqual(
            amount_in_words(Decimal("2015000.10")),
            "dwa miliony piętnaście tysięcy złotych 10/100",
        )


class SellerProfileApiTests(ApiTestCase):
    PAYLOAD = {
        "name": "Jan Kowalski IT", "nip": "526-025-02-74", "street": "Długa", "building_number": "5",
        "apartment_number": "", "postal_code": "00-950", "city": "Warszawa",
        "bank_account": "61 1090 1014 0000 0712 1981 2874", "email": "jan@example.com", "phone": "",
    }

    def test_get_returns_404_until_profile_saved(self):
        self.assertEqual(self.client_a.get("/api/profile/").status_code, 404)
        res = self.client_a.put("/api/profile/", self.PAYLOAD, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["nip"], "5260250274")
        self.assertEqual(res.data["bank_account"], "61109010140000071219812874")
        self.assertEqual(res.data["address"], "Długa 5, 00-950 Warszawa")
        # Drugi PUT aktualizuje ten sam rekord, a profil jest prywatny
        self.client_a.put("/api/profile/", {**self.PAYLOAD, "city": "Kraków"}, format="json")
        self.assertEqual(SellerProfile.objects.get(user=self.user_a).city, "Kraków")
        self.assertEqual(self.client_b.get("/api/profile/").status_code, 404)

    def test_rejects_invalid_nip_and_account(self):
        res = self.client_a.put(
            "/api/profile/", {**self.PAYLOAD, "nip": "1234567890", "bank_account": "123"}, format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("nip", res.data)
        self.assertIn("bank_account", res.data)


class RegisterTests(TestCase):
    COMPANY = {
        "name": "Nowa Firma", "nip": "5260250274", "postal_code": "00-950",
        "city": "Warszawa", "email": "nowy@example.com",
    }

    def register(self, password="Bardzo-Dlugie-Haslo-91", company=None):
        return APIClient().post(
            "/api/auth/register/",
            {"username": "nowy", "password": password, "company": company or self.COMPANY},
            format="json",
        )

    def test_register_success_does_not_return_password(self):
        res = self.register()
        self.assertEqual(res.status_code, 201, res.data)
        self.assertNotIn("password", res.data)
        user = User.objects.get(username="nowy")
        self.assertTrue(user.check_password("Bardzo-Dlugie-Haslo-91"))
        self.assertEqual(user.email, "nowy@example.com")

    def test_register_creates_seller_profile(self):
        res = self.register()
        self.assertEqual(res.data["company"]["name"], "Nowa Firma")
        self.assertEqual(SellerProfile.objects.get(user__username="nowy").nip, "5260250274")

    def test_register_rejects_weak_password(self):
        res = self.register(password="123")
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.data)
        self.assertFalse(User.objects.filter(username="nowy").exists())

    def test_register_requires_valid_company(self):
        res = self.register(company={**self.COMPANY, "nip": "1234567890"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("nip", res.data["company"])
        self.assertFalse(User.objects.filter(username="nowy").exists())


class PasswordHashingTests(TestCase):
    PASSWORD = "Bardzo-Dlugie-Haslo-91"

    def test_new_user_password_is_stored_as_bcrypt(self):
        res = APIClient().post(
            "/api/auth/register/",
            {"username": "nowy", "password": self.PASSWORD, "company": RegisterTests.COMPANY},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        stored = User.objects.get(username="nowy").password
        self.assertTrue(stored.startswith("bcrypt_sha256$"))
        self.assertNotEqual(stored, self.PASSWORD)

    def test_pbkdf2_password_is_upgraded_to_bcrypt_on_login(self):
        user = User.objects.create(
            username="stary", password=make_password(self.PASSWORD, hasher="pbkdf2_sha256")
        )
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))

        res = APIClient().post(
            "/api/auth/token/", {"username": "stary", "password": self.PASSWORD}, format="json"
        )

        self.assertEqual(res.status_code, 200, res.data)
        self.assertIn("access", res.data)
        user.refresh_from_db()
        self.assertTrue(user.password.startswith("bcrypt_sha256$"))
        self.assertTrue(user.check_password(self.PASSWORD))


def make_expense(user, title, category, expense_date, net, vat):
    return Expense.objects.create(
        user=user, title=title, category=category, expense_date=expense_date,
        net_amount=Decimal(net), vat_rate=vat,
    )


class ReportingTestCase(TestCase):
    """
    Znany zestaw danych użytkownika A (2026):
      przychód: I – 1000.00 netto (VAT 230.00, issued), II – 500.00 (VAT 40.00, paid),
                II – 300.00 szkic (pomijany), 2025-03 – 700.00 (inny rok)
      koszty:   I – 200.00 @23% (46.00) + 100.00 @8% (8.00), II – 50.00 @0%,
                2025-12-31 – 999.00, II – 400.00 usunięty miękko (pomijany)
    Użytkownik B: I – przychód 9000.00, koszt 5000.00 (nie może trafić do raportów A).
    """

    @classmethod
    def setUpTestData(cls):
        cls.user_a = User.objects.create_user("a")
        cls.user_b = User.objects.create_user("b")
        cls.contractor_a = make_contractor(cls.user_a)
        cls.contractor_b = make_contractor(cls.user_b, nip="7740001454")

        issue_invoice(make_draft(cls.user_a, cls.contractor_a, (("A", "1", "1000.00", 23),), date(2026, 1, 15)))
        mark_paid(issue_invoice(
            make_draft(cls.user_a, cls.contractor_a, (("B", "1", "500.00", 8),), date(2026, 2, 10))
        ))
        make_draft(cls.user_a, cls.contractor_a, (("C", "1", "300.00", 23),), date(2026, 2, 20))
        issue_invoice(make_draft(cls.user_a, cls.contractor_a, (("D", "1", "700.00", 23),), date(2025, 3, 5)))
        issue_invoice(make_draft(cls.user_b, cls.contractor_b, (("X", "1", "9000.00", 23),), date(2026, 1, 10)))

        cls.hosting = make_expense(cls.user_a, "Hosting", "cloud_hosting", date(2026, 1, 20), "200.00", 23)
        make_expense(cls.user_a, "Biuro", "office", date(2026, 1, 25), "100.00", 8)
        make_expense(cls.user_a, "Hosting 2", "cloud_hosting", date(2026, 2, 5), "50.00", 0)
        make_expense(cls.user_a, "Stary", "other", date(2025, 12, 31), "999.00", 23)
        make_expense(cls.user_a, "Usunięty", "office", date(2026, 2, 6), "400.00", 23).delete()
        cls.expense_b = make_expense(cls.user_b, "Koszt B", "office", date(2026, 1, 15), "5000.00", 23)

    def setUp(self):
        self.client_a = APIClient()
        self.client_a.force_authenticate(self.user_a)
        self.client_b = APIClient()
        self.client_b.force_authenticate(self.user_b)


class ExpenseApiTests(ReportingTestCase):
    def summary(self, query=""):
        res = self.client_a.get(f"/api/expenses/summary/{query}")
        self.assertEqual(res.status_code, 200, res.data)
        return res.data

    def test_summary_for_date_range_with_category_breakdown(self):
        data = self.summary("?date_from=2026-01-01&date_to=2026-01-31")
        self.assertEqual((data["count"], data["net"], data["vat"], data["gross"]), (2, "300.00", "54.00", "354.00"))
        self.assertEqual(data["by_category"], [
            {"category": "cloud_hosting", "label": "Serwery i chmura", "count": 1,
             "net": "200.00", "vat": "46.00", "gross": "246.00"},
            {"category": "office", "label": "Biuro i eksploatacja", "count": 1,
             "net": "100.00", "vat": "8.00", "gross": "108.00"},
        ])

    def test_date_bounds_are_inclusive(self):
        data = self.summary("?date_from=2026-01-20&date_to=2026-01-20")
        self.assertEqual((data["count"], data["net"]), (1, "200.00"))

    def test_summary_without_filters_skips_deleted_and_other_users(self):
        data = self.summary()
        self.assertEqual((data["count"], data["net"]), (4, "1349.00"))

    def test_summary_category_filter(self):
        data = self.summary("?category=cloud_hosting")
        self.assertEqual((data["count"], data["net"]), (2, "250.00"))

    def test_summary_empty_range_returns_zeros(self):
        data = self.summary("?date_from=2027-01-01")
        self.assertEqual((data["count"], data["net"], data["gross"], data["by_category"]), (0, "0.00", "0.00", []))

    def test_summary_invalid_filter_is_400(self):
        self.assertEqual(self.client_a.get("/api/expenses/summary/?category=xyz").status_code, 400)
        self.assertEqual(self.client_a.get("/api/expenses/summary/?date_from=jutro").status_code, 400)

    def test_list_filtering_and_ordering_by_amount(self):
        res = self.client_a.get("/api/expenses/?date_from=2026-01-01&ordering=net_amount")
        self.assertEqual(res.data["count"], 3)
        self.assertEqual([e["title"] for e in res.data["results"]], ["Hosting 2", "Biuro", "Hosting"])
        res = self.client_a.get("/api/expenses/?date_from=2026-01-01&ordering=-expense_date")
        self.assertEqual([e["title"] for e in res.data["results"]], ["Hosting 2", "Biuro", "Hosting"])

    def test_user_isolation(self):
        self.assertEqual(self.client_b.get(f"/api/expenses/{self.hosting.pk}/").status_code, 404)
        self.assertEqual(self.client_a.get(f"/api/expenses/{self.expense_b.pk}/").status_code, 404)
        res = self.client_b.get("/api/expenses/summary/")
        self.assertEqual((res.data["count"], res.data["net"]), (1, "5000.00"))

    def test_create_sets_user_and_computes_vat(self):
        res = self.client_a.post("/api/expenses/", {
            "title": "Nowy", "category": "office", "expense_date": "2026-03-01",
            "net_amount": "100.00", "vat_rate": 23, "contractor": self.contractor_a.pk,
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual((res.data["user"], res.data["vat_amount"], res.data["gross_amount"]),
                         (self.user_a.pk, "23.00", "123.00"))

    def test_contractor_is_optional_but_must_belong_to_user(self):
        payload = {"title": "Bez", "category": "other", "expense_date": "2026-03-01",
                   "net_amount": "10.00", "vat_rate": 0}
        self.assertEqual(self.client_a.post("/api/expenses/", {**payload, "contractor": None}, format="json").status_code, 201)
        res = self.client_a.post("/api/expenses/", {**payload, "contractor": self.contractor_b.pk}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("contractor", res.data)


class DashboardSummaryTests(ReportingTestCase):
    def get(self, client, year):
        res = client.get(f"/api/dashboard/summary/?year={year}")
        self.assertEqual(res.status_code, 200, res.data)
        return res.data

    def test_monthly_values_and_year_totals(self):
        data = self.get(self.client_a, 2026)
        months = data["months"]
        self.assertEqual([m["month"] for m in months], list(range(1, 13)))
        self.assertEqual(months[0], {"month": 1, "revenue_net": "1000.00", "costs_net": "300.00", "profit_net": "700.00"})
        self.assertEqual(months[1], {"month": 2, "revenue_net": "500.00", "costs_net": "50.00", "profit_net": "450.00"})
        self.assertEqual(data["totals"], {
            "revenue_net": "1500.00", "costs_net": "350.00", "profit_net": "1150.00",
            "vat_due": "270.00", "vat_input": "54.00", "vat_balance": "216.00",
        })

    def test_months_without_data_are_zero(self):
        months = self.get(self.client_a, 2026)["months"]
        for m in months[2:]:
            self.assertEqual((m["revenue_net"], m["costs_net"], m["profit_net"]), ("0.00", "0.00", "0.00"), m["month"])

    def test_year_filter_and_negative_profit(self):
        data = self.get(self.client_a, 2025)
        self.assertEqual(data["months"][2]["revenue_net"], "700.00")
        self.assertEqual(data["months"][11]["costs_net"], "999.00")
        self.assertEqual(data["totals"]["profit_net"], "-299.00")

    def test_empty_year(self):
        data = self.get(self.client_a, 2030)
        self.assertTrue(all(m["revenue_net"] == "0.00" and m["costs_net"] == "0.00" for m in data["months"]))
        self.assertEqual(data["totals"]["vat_balance"], "0.00")

    def test_user_isolation(self):
        data = self.get(self.client_b, 2026)
        self.assertEqual((data["months"][0]["revenue_net"], data["months"][0]["costs_net"]), ("9000.00", "5000.00"))
        self.assertEqual(data["totals"]["revenue_net"], "9000.00")

    def test_invalid_year_is_400(self):
        self.assertEqual(self.client_a.get("/api/dashboard/summary/?year=abc").status_code, 400)
        self.assertEqual(self.client_a.get("/api/dashboard/summary/?year=1999").status_code, 400)


def tax_years(**params):
    """Podmienia TAX_YEARS na sam rok 2026; niepodane parametry są nieskonfigurowane (None)."""
    empty = dict.fromkeys(tax_config.TAX_YEARS[2026])
    return mock.patch.object(tax_config, "TAX_YEARS", {2026: {**empty, **params}})


EMPTY_TAX_CONFIG = {}
FULL_TAX_CONFIG = dict(
    zus_social=dict.fromkeys(tax_config.ZUS_VARIANTS, Decimal("100.00")),
    health_min_liniowy=Decimal("400.00"), health_min_liniowy_january=Decimal("400.00"),
    health_deduction_limit_liniowy=Decimal("12000.00"), ryczalt_average_wage=Decimal("8000.00"),
)


class TaxEstimateApiTests(ReportingTestCase):
    def get(self, query):
        res = self.client_a.get(f"/api/dashboard/tax-estimate/{query}")
        self.assertEqual(res.status_code, 200, res.data)
        return res.data

    @tax_years(**EMPTY_TAX_CONFIG)
    def test_liniowy_with_missing_config_warns_instead_of_guessing(self):
        data = self.get("?year=2026&month=1&form=liniowy")
        self.assertEqual(
            (data["revenue_net"], data["costs_net"], data["income"], data["health_contribution"],
             data["health_deduction"], data["tax_base"], data["tax"], data["total_burden"]),
            ("1000.00", "300.00", "700.00", "34.30", "0.00", "700.00", "133.00", "167.30"),
        )
        self.assertEqual(len(data["warnings"]), 3)

    @tax_years(**FULL_TAX_CONFIG)
    def test_liniowy_with_full_config(self):
        data = self.get("?year=2026&month=1&form=liniowy")
        # dochód 1000-300-100=600; zdrowotna max(29.40, 400)=400; odliczenie min(400, 12000/12)=400
        self.assertEqual(
            (data["income"], data["health_contribution"], data["health_deduction"],
             data["tax_base"], data["tax"], data["total_burden"], data["warnings"]),
            ("600.00", "400.00", "400.00", "200.00", "38.00", "538.00", []),
        )

    @tax_years(**FULL_TAX_CONFIG)
    def test_ryczalt_with_full_config(self):
        data = self.get("?year=2026&month=1&form=ryczalt")
        # zdrowotna 8000×0.6×9%=432; odliczenie 50%=216; podstawa 1000-100-216=684; podatek 12% → 82
        self.assertEqual(
            (data["income"], data["health_contribution"], data["health_deduction"],
             data["tax_base"], data["tax_rate"], data["tax"], data["total_burden"]),
            (None, "432.00", "216.00", "684.00", "0.1200", "82.00", "614.00"),
        )

    @tax_years(**EMPTY_TAX_CONFIG)
    def test_ryczalt_without_average_wage_returns_null_health(self):
        data = self.get("?year=2026&month=2&form=ryczalt")
        self.assertIsNone(data["health_contribution"])
        self.assertEqual((data["revenue_net"], data["tax_base"], data["tax"]), ("500.00", "500.00", "60.00"))

    @tax_years(**EMPTY_TAX_CONFIG)
    def test_month_without_data_and_draft_ignored(self):
        data = self.get("?year=2026&month=3&form=liniowy")
        self.assertEqual((data["revenue_net"], data["tax"]), ("0.00", "0.00"))

    def test_invalid_params_are_400(self):
        for query in ("?year=2026&month=1", "?year=2026&month=13&form=liniowy", "?form=skala"):
            self.assertEqual(self.client_a.get(f"/api/dashboard/tax-estimate/{query}").status_code, 400, query)


class TaxServiceTests(TestCase):
    @tax_years(**EMPTY_TAX_CONFIG)
    def test_base_and_tax_round_half_up_to_full_zloty(self):
        r = estimate_tax("liniowy", Decimal("50.00"), Decimal("0.00"), Decimal("50.00"), 2026, 3)
        self.assertEqual((r["tax_base"], r["tax"]), (Decimal("50"), Decimal("10")))  # 9.50 → 10
        r = estimate_tax("liniowy", Decimal("100.50"), Decimal("0.00"), Decimal("100.50"), 2026, 3)
        self.assertEqual((r["tax_base"], r["tax"]), (Decimal("101"), Decimal("19")))  # 19.19 → 19

    @tax_years(**FULL_TAX_CONFIG)
    def test_ryczalt_health_tier_follows_year_to_date_revenue(self):
        cases = {"60000.00": "432.00", "60000.01": "720.00", "300000.00": "720.00", "300000.01": "1296.00"}
        for ytd, health in cases.items():
            r = estimate_tax("ryczalt", Decimal("1000.00"), Decimal("0.00"), Decimal(ytd), 2026, 3)
            self.assertEqual(r["health_contribution"], Decimal(health), ytd)

    @tax_years(**EMPTY_TAX_CONFIG)
    def test_warns_when_config_year_differs(self):
        r = estimate_tax("liniowy", Decimal("0"), Decimal("0"), Decimal("0"), 2025, 3)
        self.assertTrue(any("2026" in w for w in r["warnings"]))


class TaxYearParamsTests(TestCase):
    def estimate(self, form, year, month, zus=None, revenue="0"):
        return estimate_tax(form, Decimal(revenue), Decimal("0"), Decimal(revenue), year, month, zus)

    def test_every_year_defines_all_params_and_variants(self):
        for year, params in tax_config.TAX_YEARS.items():
            self.assertEqual(params.keys(), tax_config.TAX_YEARS[2026].keys(), year)
            self.assertEqual(tuple(params["zus_social"]), tax_config.ZUS_VARIANTS, year)

    def test_contributions_are_due_without_revenue(self):
        cases = {
            (2026, 2, "pelny"): ("1926.76", "432.54"), (2027, 2, "pelny"): ("2052.15", "445.50"),
            (2027, 2, "preferencyjny"): ("469.85", "445.50"), (2027, 2, "ulga_na_start"): ("0.00", "445.50"),
        }
        for (year, month, zus), (social, health) in cases.items():
            r = self.estimate("liniowy", year, month, zus)
            self.assertEqual((r["social_contributions"], r["health_contribution"], r["tax"], r["warnings"]),
                             (Decimal(social), Decimal(health), Decimal("0"), []), (year, zus))

    def test_january_keeps_previous_contribution_year_minimum(self):
        for year, health in ((2026, "314.96"), (2027, "432.54")):
            self.assertEqual(self.estimate("liniowy", year, 1)["health_contribution"], Decimal(health))

    def test_ryczalt_falls_back_to_previous_year_wage_with_warning(self):
        years = {y: dict(p) for y, p in tax_config.TAX_YEARS.items()}
        years[2027]["ryczalt_average_wage"] = None
        with mock.patch.object(tax_config, "TAX_YEARS", years):
            r = self.estimate("ryczalt", 2027, 1)
        self.assertEqual(r["health_contribution"], Decimal("498.35"))
        self.assertEqual(len(r["warnings"]), 1)
        self.assertIn("tymczasowo", r["warnings"][0])

    def test_unconfigured_year_uses_nearest_with_warning(self):
        for year, used in ((min(tax_config.TAX_YEARS) - 1, min(tax_config.TAX_YEARS)),
                           (max(tax_config.TAX_YEARS) + 1, max(tax_config.TAX_YEARS))):
            r = self.estimate("liniowy", year, 2)
            self.assertEqual(r["config_year"], used)
            self.assertIn(str(used), r["warnings"][0])


class TaxZusVariantTests(TestCase):
    def test_explicit_variant_overrides_default_amount(self):
        default = estimate_tax("liniowy", Decimal("10000"), Decimal("0"), Decimal("10000"), 2026, 3)
        start = estimate_tax("liniowy", Decimal("10000"), Decimal("0"), Decimal("10000"), 2026, 3, "ulga_na_start")
        self.assertEqual(default["social_contributions"], tax_config.TAX_YEARS[2026]["zus_social"]["pelny"])
        self.assertEqual(start["social_contributions"], Decimal("0.00"))
        self.assertEqual(start["income"], Decimal("10000"))

    def test_api_accepts_known_variant_and_rejects_unknown(self):
        client = APIClient()
        client.force_authenticate(User.objects.create_user("zus"))
        url = "/api/dashboard/tax-estimate/?year=2026&month=1&form=liniowy&zus="
        self.assertEqual(client.get(url + "preferencyjny").data["social_contributions"], "456.18")
        self.assertEqual(client.get(url + "nieznany").status_code, 400)


class InvoiceListTests(ApiTestCase):
    def post_invoice(self, issue_date, price="100.00"):
        res = self.client_a.post("/api/invoices/", {
            "contractor": self.contractor_a.pk, "issue_date": issue_date, "sale_date": issue_date,
            "due_date": issue_date,
            "items": [{"name": "Usługa", "quantity": "1", "unit_net_price": price, "vat_rate": 23}],
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        return res.data["id"]

    def setUp(self):
        super().setUp()
        self.january = self.post_invoice("2026-01-10")
        self.march = self.post_invoice("2026-03-10", price="200.00")
        self.may_draft = self.post_invoice("2026-05-10", price="400.00")
        self.client_a.post(f"/api/invoices/{self.january}/issue/")
        self.client_a.post(f"/api/invoices/{self.march}/issue/")
        self.client_a.post(f"/api/invoices/{self.march}/mark-paid/")

    def ids(self, query):
        return [row["id"] for row in self.client_a.get(f"/api/invoices/{query}").data["results"]]

    def test_filter_by_status_and_date_range(self):
        self.assertEqual(self.ids("?status=draft"), [self.may_draft])
        self.assertEqual(self.ids("?date_from=2026-02-01&date_to=2026-04-30"), [self.march])

    def test_search_by_number_and_buyer(self):
        self.assertEqual(self.ids("?search=FV/2026/002"), [self.march])
        self.assertEqual(len(self.ids("?search=Firma a")), 3)
        self.assertEqual(self.ids("?search=nie-ma-takiej"), [])

    def test_ordering_by_total_gross(self):
        self.assertEqual(self.ids("?ordering=total_gross"), [self.january, self.march, self.may_draft])

    def test_summary_counts_all_filtered_invoices(self):
        res = self.client_a.get("/api/invoices/summary/")
        self.assertEqual(res.data, {"count": 3, "total_gross": "861.00", "paid_gross": "246.00"})
        res = self.client_a.get("/api/invoices/summary/?status=draft")
        self.assertEqual(res.data, {"count": 1, "total_gross": "492.00", "paid_gross": "0.00"})
        self.assertEqual(self.client_b.get("/api/invoices/summary/").data["count"], 0)

    def test_due_date_cannot_precede_issue_date(self):
        res = self.client_a.post("/api/invoices/", {
            "contractor": self.contractor_a.pk, "issue_date": "2026-06-10", "sale_date": "2026-06-10",
            "due_date": "2026-06-09",
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("due_date", res.data)
        # PATCH samej daty wystawienia też jest sprawdzany względem zapisanego terminu
        res = self.client_a.patch(
            f"/api/invoices/{self.may_draft}/", {"issue_date": "2026-05-11"}, format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("due_date", res.data)

    def test_contractor_search(self):
        other = make_contractor(self.user_a, nip="7740001454")
        Contractor.objects.filter(pk=other.pk).update(name="Inna Spółka")
        res = self.client_a.get("/api/contractors/?search=Inna")
        self.assertEqual([c["nip"] for c in res.data["results"]], ["7740001454"])


class AuthSecurityTests(TestCase):
    PASSWORD = "Bardzo-Dlugie-Haslo-91"

    def setUp(self):
        # Licznik throttlingu jest w cache – czyścimy go, żeby testy logowania nie wpływały na siebie
        cache.clear()
        self.addCleanup(cache.clear)
        User.objects.create_user("auth", password=self.PASSWORD)

    def login(self, password=None):
        return APIClient().post(
            "/api/auth/token/", {"username": "auth", "password": password or self.PASSWORD}, format="json"
        )

    def test_login_is_throttled_after_10_attempts_per_minute(self):
        for _ in range(10):
            self.assertEqual(self.login(password="zle-haslo").status_code, 401)
        res = self.login()
        self.assertEqual(res.status_code, 429)
        self.assertIn("Retry-After", res)

    def assert_throttled_after(self, limit, call, ok):
        for _ in range(limit):
            self.assertIn(call().status_code, ok)
        res = call()
        self.assertEqual(res.status_code, 429)
        self.assertIn("Retry-After", res)

    def test_admin_login_is_throttled(self):
        client = APIClient()
        self.assert_throttled_after(
            10, lambda: client.post("/admin/login/", {"username": "auth", "password": "zle"}), ok=(200,))
        # Limit dotyczy prób logowania, a nie wyświetlenia formularza
        self.assertEqual(client.get("/admin/login/").status_code, 200)

    def test_registration_is_throttled(self):
        self.assert_throttled_after(
            20, lambda: APIClient().post("/api/auth/register/", {}, format="json"), ok=(400,))

    def test_expensive_actions_are_throttled_per_user(self):
        user = User.objects.get(username="auth")
        client, other = APIClient(), APIClient()
        client.force_authenticate(user)
        other.force_authenticate(User.objects.create_user("drugi"))
        url = "/api/invoices/999999/pdf/"
        self.assert_throttled_after(20, lambda: client.get(url), ok=(404,))
        # Zablokowany PDF nie blokuje reszty aplikacji ani innych kont
        self.assertEqual(client.get("/api/invoices/").status_code, 200)
        self.assertEqual(other.get(url).status_code, 404)

    def test_every_endpoint_has_general_user_limit(self):
        client = APIClient()
        client.force_authenticate(User.objects.get(username="auth"))
        self.assert_throttled_after(300, lambda: client.get("/api/contractors/"), ok=(200,))

    def test_logout_blacklists_refresh_token(self):
        refresh = self.login().data["refresh"]
        client = APIClient()
        self.assertEqual(client.post("/api/auth/logout/", {"refresh": refresh}, format="json").status_code, 200)
        res = client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(res.status_code, 401)


def gus_response(body=""):
    return mock.Mock(text=body, raise_for_status=mock.Mock())


GUS_LOGIN = "<ZalogujResult>sid-123</ZalogujResult>"
GUS_FOUND = (
    "<DaneSzukajPodmiotyResult>&lt;root&gt;&lt;dane&gt;"
    "&lt;Regon&gt;012100784&lt;/Regon&gt;&lt;Nip&gt;5261040828&lt;/Nip&gt;"
    "&lt;Nazwa&gt;GŁÓWNY URZĄD STATYSTYCZNY&lt;/Nazwa&gt;"
    "&lt;Wojewodztwo&gt;MAZOWIECKIE&lt;/Wojewodztwo&gt;&lt;Miejscowosc&gt;Warszawa&lt;/Miejscowosc&gt;"
    "&lt;KodPocztowy&gt;00-925&lt;/KodPocztowy&gt;&lt;Ulica&gt;ul. Test-Krucza&lt;/Ulica&gt;"
    "&lt;NrNieruchomosci&gt;208&lt;/NrNieruchomosci&gt;&lt;NrLokalu&gt;&lt;/NrLokalu&gt;"
    "&lt;/dane&gt;&lt;/root&gt;</DaneSzukajPodmiotyResult>"
)
GUS_EMPTY = "<DaneSzukajPodmiotyResult></DaneSzukajPodmiotyResult>"
# Prawdziwy format odpowiedzi GUS dla NIP z poprawną sumą kontrolną, którego nie ma w rejestrze
GUS_NOT_FOUND = (
    "<DaneSzukajPodmiotyResult>&lt;root&gt;&#xD;&lt;dane&gt;&#xD;"
    "&lt;ErrorCode&gt;4&lt;/ErrorCode&gt;&#xD;"
    "&lt;ErrorMessagePl&gt;Nie znaleziono podmiotu dla podanych kryteriów wyszukiwania.&lt;/ErrorMessagePl&gt;&#xD;"
    "&lt;ErrorMessageEn&gt;No data found for the specified search criteria.&lt;/ErrorMessageEn&gt;&#xD;"
    "&lt;Nip&gt;2043321812&lt;/Nip&gt;&#xD;"
    "&lt;/dane&gt;&#xD;&lt;/root&gt;</DaneSzukajPodmiotyResult>"
)
GUS_OTHER_ERROR = (
    "<DaneSzukajPodmiotyResult>&lt;root&gt;&lt;dane&gt;"
    "&lt;ErrorCode&gt;7&lt;/ErrorCode&gt;&lt;ErrorMessagePl&gt;Brak sesji.&lt;/ErrorMessagePl&gt;"
    "&lt;/dane&gt;&lt;/root&gt;</DaneSzukajPodmiotyResult>"
)


class GusBirServiceTests(ApiTestCase):
    # Usługa GUS jest podmieniona – testy nie wychodzą do sieci
    URL = "/api/contractors/gus-lookup/?nip=5261040828"

    def gus_replies(self, *bodies):
        return mock.patch("core.gus_service.requests.post", side_effect=[gus_response(b) for b in bodies])

    def test_returns_company_data(self):
        with self.gus_replies(GUS_LOGIN, GUS_FOUND, "") as post:
            res = self.client_a.get(self.URL)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["name"], "GŁÓWNY URZĄD STATYSTYCZNY")
        self.assertEqual(res.data["regon"], "012100784")
        self.assertEqual(res.data["building_number"], "208")
        self.assertEqual(res.data["apartment_number"], "")
        # Zaloguj, DaneSzukajPodmioty, Wyloguj – sesja GUS jest zawsze zamykana
        self.assertEqual(post.call_count, 3)

    def test_unknown_company_gives_404(self):
        with self.gus_replies(GUS_LOGIN, GUS_EMPTY, "") as post:
            res = self.client_a.get(self.URL)
        self.assertEqual(res.status_code, 404)
        self.assertIn("5261040828", res.data["detail"])
        self.assertEqual(post.call_count, 3)

    def test_nip_missing_in_registry_gives_404(self):
        # NIP z poprawną sumą kontrolną, ale nieistniejący: GUS zwraca ErrorCode 4 zamiast danych
        with self.gus_replies(GUS_LOGIN, GUS_NOT_FOUND, "") as post:
            res = self.client_a.get("/api/contractors/gus-lookup/?nip=2043321812")
        self.assertEqual(res.status_code, 404, res.data)
        self.assertIn("2043321812", res.data["detail"])
        self.assertEqual(post.call_count, 3)

    def test_other_gus_error_gives_502(self):
        with self.gus_replies(GUS_LOGIN, GUS_OTHER_ERROR, "") as post:
            res = self.client_a.get(self.URL)
        self.assertEqual(res.status_code, 502, res.data)
        self.assertEqual(post.call_count, 3)

    def test_connection_error_gives_502(self):
        with mock.patch("core.gus_service.requests.post", side_effect=requests.ConnectionError("brak sieci")):
            res = self.client_a.get(self.URL)
        self.assertEqual(res.status_code, 502)
        self.assertIn("GUS", res.data["detail"])

    def test_invalid_nip_does_not_call_gus(self):
        with mock.patch("core.gus_service.requests.post") as post:
            res = self.client_a.get("/api/contractors/gus-lookup/?nip=1234567890")
        self.assertEqual(res.status_code, 400)
        post.assert_not_called()


# --- KSeF 2.0 (środowisko testowe MF) – bez dostępu do sieci ------------------------

import re  # noqa: E402
import xml.etree.ElementTree as ET  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from django.template.loader import render_to_string  # noqa: E402
from django.test import override_settings  # noqa: E402
from ksef2 import KSeFInvoiceRejectedError, KSeFTransportError  # noqa: E402

from . import ksef_service  # noqa: E402
from .fa3_service import FA3_SCHEMA, Fa3Error, build_fa3_xml, validate_fa3  # noqa: E402

FA3_NS = {"fa": "http://crd.gov.pl/wzor/2025/06/25/13775/"}
SELLER_NIP = "5260250274"  # NIP z make_seller_profile
MIXED_ITEMS = [
    {"name": "Programowanie", "quantity": "10", "unit": "godz.", "unit_net_price": "150.00", "vat_rate": 23},
    {"name": "Hosting", "quantity": "1", "unit_net_price": "33.33", "vat_rate": 23},
    {"name": "Szkolenie", "quantity": "2", "unit_net_price": "99.99", "vat_rate": 8},
    {"name": "Książka", "quantity": "1", "unit_net_price": "49.90", "vat_rate": 5},
    {"name": "Usługa 0%", "quantity": "1.5", "unit_net_price": "200.00", "vat_rate": 0},
]


def ksef_accepted(ksef_number="5260250274-20260301-0100A0B0C0D0-E1"):
    return mock.patch.object(ksef_service, "_submit", return_value=SimpleNamespace(ksef_number=ksef_number))


def ksef_rejected(code=450, description="Błąd weryfikacji semantyki dokumentu faktury",
                  details=("Nieprawidłowy NIP nabywcy",)):
    status = SimpleNamespace(status=SimpleNamespace(
        code=code, description=description, details=list(details), extensions=None,
    ))
    return mock.patch.object(ksef_service, "_submit", side_effect=KSeFInvoiceRejectedError("REF-1", status))


@override_settings(KSEF_ENABLED=True, KSEF_NIP=SELLER_NIP)
class KsefTestCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        make_seller_profile(self.user_a)

    def issued(self, items=None, contractor=None, **extra):
        res = self.create_invoice(items=items, contractor=contractor)
        self.assertEqual(res.status_code, 201, res.data)
        if extra:
            Invoice.objects.filter(pk=res.data["id"]).update(**extra)
        return issue_invoice(Invoice.objects.get(pk=res.data["id"]))

    def send(self, invoice, client=None):
        return (client or self.client_a).post(f"/api/invoices/{invoice.pk}/send-ksef/")


class Fa3XmlTests(KsefTestCase):
    def parse(self, invoice):
        xml = build_fa3_xml(invoice)
        return xml, ET.fromstring(xml)

    def test_xml_with_many_items_and_rates_is_valid_against_xsd(self):
        invoice = self.issued(items=MIXED_ITEMS, sale_date=date(2026, 2, 27))
        xml, root = self.parse(invoice)
        self.assertTrue(FA3_SCHEMA.is_valid(xml.decode()))
        self.assertEqual(root.find("fa:Fa/fa:P_2", FA3_NS).text, "FV/2026/001")
        self.assertEqual(root.find("fa:Fa/fa:P_6", FA3_NS).text, "2026-02-27")
        self.assertEqual(root.find("fa:Podmiot1/fa:DaneIdentyfikacyjne/fa:NIP", FA3_NS).text, SELLER_NIP)
        self.assertEqual(root.find("fa:Podmiot2/fa:JST", FA3_NS).text, "2")
        self.assertEqual(root.find("fa:Podmiot2/fa:GV", FA3_NS).text, "2")
        rates = [r.text for r in root.findall("fa:Fa/fa:FaWiersz/fa:P_12", FA3_NS)]
        self.assertEqual(rates, ["23", "23", "8", "5", "0 KR"])

    def test_rate_totals_match_invoice_totals(self):
        invoice = self.issued(items=MIXED_ITEMS)
        _, root = self.parse(invoice)

        def amount(field):
            el = root.find(f"fa:Fa/fa:{field}", FA3_NS)
            return Decimal(el.text) if el is not None else None

        expected = {
            "P_13_1": Decimal("1533.33"), "P_14_1": Decimal("352.67"),  # 1500 + 33.33; 345.00 + 7.67
            "P_13_2": Decimal("199.98"), "P_14_2": Decimal("16.00"),
            "P_13_3": Decimal("49.90"), "P_14_3": Decimal("2.50"),
            "P_13_6_1": Decimal("300.00"),
        }
        self.assertEqual({f: amount(f) for f in expected}, expected)
        self.assertEqual(amount("P_15"), invoice.total_gross)
        self.assertEqual(sum(v for f, v in expected.items() if f.startswith("P_13")), invoice.total_net)
        self.assertEqual(sum(v for f, v in expected.items() if f.startswith("P_14")), invoice.total_vat)
        self.assertIsNone(root.find("fa:Fa/fa:P_6", FA3_NS))  # data sprzedaży = data wystawienia

    def test_special_characters_are_escaped(self):
        self.contractor_a.name = 'Kowalski & Syn <IT> "Sp. z o.o."'
        self.contractor_a.save()
        invoice = self.issued(items=[{"name": "Usługa <A&B>", "quantity": "1",
                                      "unit_net_price": "10.00", "vat_rate": 23}])
        xml, root = self.parse(invoice)
        self.assertIn(b"Kowalski &amp; Syn &lt;IT&gt;", xml)
        self.assertEqual(root.find("fa:Podmiot2/fa:DaneIdentyfikacyjne/fa:Nazwa", FA3_NS).text,
                         'Kowalski & Syn <IT> "Sp. z o.o."')
        self.assertEqual(root.find("fa:Fa/fa:FaWiersz/fa:P_7", FA3_NS).text, "Usługa <A&B>")

    def test_invalid_xml_reports_field_name(self):
        xml = build_fa3_xml(self.issued()).replace(b"<KodWaluty>PLN</KodWaluty>", b"<KodWaluty>XYZ</KodWaluty>")
        with self.assertRaisesMessage(Fa3Error, "KodWaluty"):
            validate_fa3(xml)

    def test_xsd_error_returns_400_and_keeps_status(self):
        invoice = self.issued()
        with mock.patch("core.fa3_service.validate_fa3", side_effect=Fa3Error("pole P_2: błąd")), \
                ksef_accepted() as submit:
            res = self.send(invoice)
        self.assertEqual(res.status_code, 400)
        self.assertIn("P_2", res.data["detail"])
        submit.assert_not_called()
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).ksef_status, "none")


class KsefSendApiTests(KsefTestCase):
    def test_accepted_saves_number_and_hash(self):
        invoice = self.issued()
        with ksef_accepted() as submit:
            res = self.send(invoice)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["ksef_status"], "accepted")
        self.assertEqual(res.data["ksef_number"], "5260250274-20260301-0100A0B0C0D0-E1")
        sent_xml = submit.call_args.args[0]
        invoice.refresh_from_db()
        self.assertEqual(invoice.ksef_xml_hash, ksef_service.xml_hash(sent_xml))
        self.assertEqual(invoice.ksef_error, "")
        self.assertIsNotNone(invoice.ksef_sent_at)

    def test_rejected_saves_error_and_returns_400(self):
        invoice = self.issued()
        with ksef_rejected():
            res = self.send(invoice)
        self.assertEqual(res.status_code, 400)
        self.assertIn("Nieprawidłowy NIP nabywcy", res.data["ksef_error"])
        invoice.refresh_from_db()
        self.assertEqual(invoice.ksef_status, "rejected")
        self.assertIn("450", invoice.ksef_error)
        self.assertIsNone(invoice.ksef_number)

    def test_rejected_invoice_can_be_sent_again(self):
        invoice = self.issued()
        with ksef_rejected():
            self.send(invoice)
        with ksef_accepted():
            res = self.send(invoice)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["ksef_error"], "")

    def test_connection_error_returns_502_without_status_change(self):
        invoice = self.issued()
        error = KSeFTransportError("Connection refused", method="POST", path="/sessions/online")
        with mock.patch.object(ksef_service, "_submit", side_effect=error):
            res = self.send(invoice)
        self.assertEqual(res.status_code, 502)
        invoice.refresh_from_db()
        self.assertEqual((invoice.ksef_status, invoice.ksef_sent_at), ("none", None))

    def test_draft_returns_400(self):
        draft_id = self.create_invoice().data["id"]
        with ksef_accepted() as submit:
            res = self.client_a.post(f"/api/invoices/{draft_id}/send-ksef/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("wystawioną", res.data["detail"])
        submit.assert_not_called()

    def test_already_accepted_returns_400(self):
        invoice = self.issued()
        with ksef_accepted():
            self.assertEqual(self.send(invoice).status_code, 200)
        with ksef_accepted() as submit:
            res = self.send(invoice)
        self.assertEqual(res.status_code, 400)
        self.assertIn("już przyjęta", res.data["detail"])
        submit.assert_not_called()

    def test_other_users_invoice_returns_404(self):
        invoice = self.issued()
        with ksef_accepted() as submit:
            res = self.send(invoice, client=self.client_b)
        self.assertEqual(res.status_code, 404)
        submit.assert_not_called()

    @override_settings(KSEF_NIP="5261040828")
    def test_seller_nip_different_from_ksef_nip_returns_400(self):
        invoice = self.issued()
        with ksef_accepted() as submit:
            res = self.send(invoice)
        self.assertEqual(res.status_code, 400)
        self.assertIn("KSEF_NIP", res.data["detail"])
        submit.assert_not_called()

    @override_settings(KSEF_ENABLED=False)
    def test_disabled_integration_returns_503(self):
        with ksef_accepted() as submit:
            res = self.send(self.issued())
        self.assertEqual(res.status_code, 503)
        submit.assert_not_called()

    def test_ksef_fields_are_read_only_in_api(self):
        draft_id = self.create_invoice().data["id"]
        res = self.client_a.patch(f"/api/invoices/{draft_id}/",
                                  {"ksef_status": "accepted", "ksef_number": "X"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data["ksef_status"], res.data["ksef_number"]), ("none", None))


class KsefPdfTests(KsefTestCase):
    def accepted(self):
        invoice = self.issued()
        with ksef_accepted("5260250274-20260301-ABCDEF123456-7F"):
            self.assertEqual(self.send(invoice).status_code, 200)
        return Invoice.objects.get(pk=invoice.pk)

    def test_verification_url_format(self):
        invoice = self.accepted()
        url = ksef_service.verification_url(invoice)
        self.assertRegex(
            url, rf"^https://qr-test\.ksef\.mf\.gov\.pl/invoice/{SELLER_NIP}/01-03-2026/[A-Za-z0-9_-]{{43}}$"
        )
        self.assertNotIn("=", url)
        self.assertEqual(ksef_service.xml_hash(b"abc"), "ungWv48Bz-pBQUDeXa4iI7ADYaOWF3qctBD_YfIAFa0")

    def test_pdf_of_accepted_invoice_has_qr_and_ksef_number(self):
        invoice = self.accepted()
        context = build_context(invoice)
        self.assertTrue(context["ksef_qr"].startswith("data:image/png;base64,"))
        html = render_to_string("invoices/invoice_pdf.html", context)
        self.assertIn("5260250274-20260301-ABCDEF123456-7F", html)
        self.assertIn(context["ksef_url"], html)
        res = self.client_a.get(f"/api/invoices/{invoice.pk}/pdf/")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.content.startswith(b"%PDF"))

    def test_pdf_of_unsent_invoice_has_no_qr(self):
        context = build_context(self.issued())
        self.assertNotIn("ksef_qr", context)
        html = render_to_string("invoices/invoice_pdf.html", context)
        self.assertIsNone(re.search(r"KSeF|data:image/png", html))
