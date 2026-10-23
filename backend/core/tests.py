import threading
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from .invoice_service import issue_invoice
from .models import Contractor, Invoice, InvoiceItem


def make_contractor(user, nip="5261040828"):
    return Contractor.objects.create(
        user=user, nip=nip, name=f"Firma {user.username}", street="Prosta",
        building_number="1", postal_code="00-001", city="Warszawa",
    )


def make_draft(user, contractor, items=(("Usługa", "1", "100.00", 23),)):
    invoice = Invoice.objects.create(
        user=user, contractor=contractor, issue_date=date(2026, 3, 1),
        sale_date=date(2026, 3, 1), due_date=date(2026, 3, 15),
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


class RegisterTests(TestCase):
    def test_register_success_does_not_return_password(self):
        res = APIClient().post(
            "/api/auth/register/", {"username": "nowy", "password": "Bardzo-Dlugie-Haslo-91"}, format="json"
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertNotIn("password", res.data)
        self.assertTrue(User.objects.get(username="nowy").check_password("Bardzo-Dlugie-Haslo-91"))

    def test_register_rejects_weak_password(self):
        res = APIClient().post("/api/auth/register/", {"username": "nowy", "password": "123"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.data)
        self.assertFalse(User.objects.filter(username="nowy").exists())
