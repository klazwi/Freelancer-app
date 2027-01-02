from decimal import Decimal

import requests
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncMonth
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from . import invoice_service, ksef_service, pdf_service
from .filters import ExpenseFilter, InvoiceFilter
from .gus_service import GusBirService
from .invoice_service import InvalidInvoiceTransition
from .models import Contractor, Expense, Invoice, SellerProfile
from .serializers import (
    ContractorSerializer,
    DashboardSummarySerializer,
    ExpenseSerializer,
    ExpenseSummarySerializer,
    InvoiceSerializer,
    InvoiceSummarySerializer,
    RegisterSerializer,
    SellerProfileSerializer,
    TaxEstimateQuerySerializer,
    TaxEstimateSerializer,
    YearQuerySerializer,
)
from .tax_service import estimate_tax
from .throttling import GusThrottle, KsefThrottle, PdfThrottle

ZERO = Decimal("0.00")
# Faktury liczone jako przychód (szkice pomijane)
REVENUE_STATUSES = ("issued", "paid")


def money_sum(field, **kwargs):
    # Sum zwraca NULL dla pustego zbioru – Coalesce zamienia go na 0.00
    return Coalesce(
        Sum(field, **kwargs), Value(ZERO), output_field=DecimalField(max_digits=14, decimal_places=2)
    )


class LoginView(TokenObtainPairView):
    # Limit prób logowania (ochrona przed zgadywaniem haseł); stawka w REST_FRAMEWORK
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    # Bez uwierzytelniania: wygasły token w nagłówku nie blokuje rejestracji
    authentication_classes = []
    # Ochrona przed masowym zakładaniem kont
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"


class SellerProfileView(APIView):
    serializer_class = SellerProfileSerializer

    @extend_schema(summary="Profil sprzedawcy (sekcja „O mnie”)", responses=SellerProfileSerializer)
    def get(self, request):
        profile = SellerProfile.objects.filter(user=request.user).first()
        if profile is None:
            return Response({"detail": "Profil sprzedawcy nie został jeszcze uzupełniony."},
                            status=status.HTTP_404_NOT_FOUND)
        return Response(SellerProfileSerializer(profile).data)

    @extend_schema(
        summary="Utworzenie lub aktualizacja profilu sprzedawcy",
        request=SellerProfileSerializer,
        responses=SellerProfileSerializer,
    )
    def put(self, request):
        profile = SellerProfile.objects.filter(user=request.user).first()
        serializer = SellerProfileSerializer(profile, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)
        return Response(serializer.data)


class ContractorViewSet(viewsets.ModelViewSet):
    queryset = Contractor.objects.none()  # model dla schematu OpenAPI; dane z get_queryset()
    serializer_class = ContractorSerializer
    search_fields = ["name", "nip"]

    def get_queryset(self):
        return Contractor.objects.filter(user=self.request.user).order_by("name", "id")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["get"], url_path="gus-lookup",
            throttle_classes=[UserRateThrottle, GusThrottle])
    def gus_lookup(self, request):
        nip = request.query_params.get("nip", "")
        try:
            data = GusBirService().fetch_by_nip(nip)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except LookupError as e:
            return Response({"detail": str(e)}, status=status.HTTP_404_NOT_FOUND)
        except (RuntimeError, requests.RequestException):
            return Response(
                {"detail": "Usługa GUS jest niedostępna. Spróbuj ponownie później."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(data)


INVOICE_FILTER_PARAMS = [
    OpenApiParameter("status", OpenApiTypes.STR, enum=[s for s, _ in Invoice.STATUS_CHOICES]),
    OpenApiParameter("contractor", OpenApiTypes.INT, description="ID kontrahenta."),
    OpenApiParameter("date_from", OpenApiTypes.DATE, description="Data wystawienia od (włącznie)."),
    OpenApiParameter("date_to", OpenApiTypes.DATE, description="Data wystawienia do (włącznie)."),
    OpenApiParameter("search", OpenApiTypes.STR, description="Numer faktury, nazwa lub NIP nabywcy."),
]


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.none()
    serializer_class = InvoiceSerializer
    filterset_class = InvoiceFilter
    search_fields = ["invoice_number", "buyer_name_snapshot", "buyer_nip_snapshot"]
    ordering_fields = ["issue_date", "due_date", "total_gross"]

    def get_queryset(self):
        return (
            Invoice.objects.filter(user=self.request.user)
            .select_related("contractor")
            .prefetch_related("items")
            .order_by("-issue_date", "-id")
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def destroy(self, request, *args, **kwargs):
        invoice = self.get_object()
        if invoice.status != "draft":
            return Response(
                {"detail": "Usunąć można tylko fakturę w stanie szkicu."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invoice.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        summary="Podsumowanie faktur",
        description="Liczba i sumy brutto wszystkich faktur spełniających filtry (nie tylko bieżącej strony).",
        parameters=INVOICE_FILTER_PARAMS,
        responses=InvoiceSummarySerializer,
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def summary(self, request):
        # filter_queryset stosuje te same filtry i wyszukiwanie co lista
        qs = self.filter_queryset(self.get_queryset()).order_by()
        # Aliasy agregatów nie mogą nazywać się tak jak pola modelu (total_gross)
        totals = qs.aggregate(
            count=Count("id"),
            gross=money_sum("total_gross"),
            paid=money_sum("total_gross", filter=Q(status="paid")),
        )
        data = {"count": totals["count"], "total_gross": totals["gross"], "paid_gross": totals["paid"]}
        return Response(InvoiceSummarySerializer(data).data)

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        return self._transition(invoice_service.issue_invoice)

    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        return self._transition(invoice_service.mark_paid)

    @extend_schema(
        summary="Faktura w PDF",
        description=(
            "Dokument A4 generowany przez WeasyPrint. Dostępny tylko dla właściciela (cudza faktura → 404) "
            "i tylko dla faktur wystawionych/opłaconych (szkic → 400). Wymaga profilu sprzedawcy."
        ),
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    @action(detail=True, methods=["get"], throttle_classes=[UserRateThrottle, PdfThrottle])
    def pdf(self, request, pk=None):
        invoice = self.get_object()
        try:
            content = pdf_service.render_invoice_pdf(invoice)
        except pdf_service.InvoicePdfError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        response = HttpResponse(content, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{pdf_service.pdf_filename(invoice)}"'
        return response

    @extend_schema(
        summary="Wysyłka faktury do KSeF (środowisko testowe MF)",
        description=(
            "Generuje XML FA(3), waliduje go względem XSD MF i wysyła w sesji online KSeF TEST. "
            "Szkic, faktura już przyjęta, błąd walidacji, NIP sprzedawcy ≠ KSEF_NIP lub odrzucenie "
            "przez KSeF → 400 (odrzucenie zapisuje `ksef_error`); integracja wyłączona → 503; "
            "brak połączenia z KSeF → 502 (status bez zmian). Cudza faktura → 404."
        ),
        request=None,
        responses={200: InvoiceSerializer, 400: OpenApiTypes.OBJECT, 502: OpenApiTypes.OBJECT,
                   503: OpenApiTypes.OBJECT},
    )
    @action(detail=True, methods=["post"], url_path="send-ksef",
            throttle_classes=[UserRateThrottle, KsefThrottle])
    def send_ksef(self, request, pk=None):
        invoice = self.get_object()
        try:
            invoice = ksef_service.send_invoice(invoice)
        except ksef_service.KsefDisabledError as e:
            return Response({"detail": str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except ksef_service.KsefRejectedError as e:
            return Response({"detail": f"KSeF odrzucił fakturę: {e}", "ksef_error": str(e)},
                            status=status.HTTP_400_BAD_REQUEST)
        except ksef_service.KsefError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except ksef_service.KsefConnectionError as e:
            return Response({"detail": str(e)}, status=status.HTTP_502_BAD_GATEWAY)
        return Response(self.get_serializer(invoice).data)

    def _transition(self, service_fn):
        try:
            invoice = service_fn(self.get_object())
        except InvalidInvoiceTransition as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(invoice).data)


EXPENSE_FILTER_PARAMS = [
    OpenApiParameter("date_from", OpenApiTypes.DATE, description="Data wydatku od (włącznie)."),
    OpenApiParameter("date_to", OpenApiTypes.DATE, description="Data wydatku do (włącznie)."),
    OpenApiParameter(
        "category", OpenApiTypes.STR, enum=[c for c, _ in Expense.CATEGORY_CHOICES],
        description="Kategoria wydatku.",
    ),
]


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.none()
    serializer_class = ExpenseSerializer
    filterset_class = ExpenseFilter
    ordering_fields = ["expense_date", "net_amount", "gross_amount"]
    ordering = ["-expense_date", "-id"]

    def get_queryset(self):
        return Expense.objects.filter(user=self.request.user).select_related("contractor")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(
        summary="Podsumowanie wydatków",
        description="Sumy netto/VAT/brutto i rozbicie po kategoriach dla wydatków spełniających filtry.",
        parameters=EXPENSE_FILTER_PARAMS,
        responses=ExpenseSummarySerializer,
    )
    @action(detail=False, methods=["get"], filter_backends=[])
    def summary(self, request):
        filterset = ExpenseFilter(request.query_params, queryset=self.get_queryset())
        if not filterset.is_valid():
            raise ValidationError(filterset.errors)
        # order_by() usuwa domyślne sortowanie, które trafiłoby do GROUP BY
        qs = filterset.qs.order_by()
        totals = qs.aggregate(
            count=Count("id"),
            net=money_sum("net_amount"),
            vat=money_sum("vat_amount"),
            gross=money_sum("gross_amount"),
        )
        by_category = (
            qs.values("category")
            .annotate(
                count=Count("id"),
                net=money_sum("net_amount"),
                vat=money_sum("vat_amount"),
                gross=money_sum("gross_amount"),
            )
            .order_by("category")
        )
        labels = dict(Expense.CATEGORY_CHOICES)
        data = {
            **totals,
            "by_category": [{**row, "label": labels.get(row["category"], row["category"])} for row in by_category],
        }
        return Response(ExpenseSummarySerializer(data).data)


class DashboardSummaryView(APIView):
    @extend_schema(
        summary="Podsumowanie roku",
        description=(
            "Przychód netto (faktury wystawione i opłacone wg daty wystawienia), koszty netto "
            "i zysk dla każdego miesiąca roku (miesiące bez danych = 0) oraz sumy roczne z saldem VAT."
        ),
        parameters=[YearQuerySerializer],
        responses=DashboardSummarySerializer,
    )
    def get(self, request):
        query = YearQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        year = query.validated_data["year"]

        invoices = Invoice.objects.filter(
            user=request.user, status__in=REVENUE_STATUSES, issue_date__year=year
        )
        expenses = Expense.objects.filter(user=request.user, expense_date__year=year)

        revenue_by_month = {
            row["month"].month: row["net"]
            for row in invoices.annotate(month=TruncMonth("issue_date"))
            .values("month").annotate(net=money_sum("total_net")).order_by("month")
        }
        costs_by_month = {
            row["month"].month: row["net"]
            for row in expenses.annotate(month=TruncMonth("expense_date"))
            .values("month").annotate(net=money_sum("net_amount")).order_by("month")
        }
        months = []
        for m in range(1, 13):
            revenue = revenue_by_month.get(m, ZERO)
            costs = costs_by_month.get(m, ZERO)
            months.append({"month": m, "revenue_net": revenue, "costs_net": costs, "profit_net": revenue - costs})

        inv_totals = invoices.aggregate(revenue_net=money_sum("total_net"), vat_due=money_sum("total_vat"))
        exp_totals = expenses.aggregate(costs_net=money_sum("net_amount"), vat_input=money_sum("vat_amount"))
        totals = {
            **inv_totals,
            **exp_totals,
            "profit_net": inv_totals["revenue_net"] - exp_totals["costs_net"],
            "vat_balance": inv_totals["vat_due"] - exp_totals["vat_input"],
        }
        return Response(DashboardSummarySerializer({"year": year, "months": months, "totals": totals}).data)


class TaxEstimateView(APIView):
    @extend_schema(
        summary="Szacunek podatku i składek za miesiąc",
        description=(
            "Uproszczony szacunek na podstawie faktur wystawionych/opłaconych i wydatków z danego miesiąca. "
            "Parametry pochodzą z core/tax_config.py; brakujące (TODO) są pomijane i zgłaszane w `warnings`."
        ),
        parameters=[TaxEstimateQuerySerializer],
        responses=TaxEstimateSerializer,
    )
    def get(self, request):
        query = TaxEstimateQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        year, month, form = (query.validated_data[k] for k in ("year", "month", "form"))
        zus = query.validated_data.get("zus")

        invoices = Invoice.objects.filter(
            user=request.user, status__in=REVENUE_STATUSES, issue_date__year=year
        )
        revenue = invoices.filter(issue_date__month=month).aggregate(v=money_sum("total_net"))["v"]
        ytd_revenue = invoices.filter(issue_date__month__lte=month).aggregate(v=money_sum("total_net"))["v"]
        costs = Expense.objects.filter(
            user=request.user, expense_date__year=year, expense_date__month=month
        ).aggregate(v=money_sum("net_amount"))["v"]

        result = estimate_tax(form, revenue, costs, ytd_revenue, year, month, zus)
        result.update(year=year, month=month, form=form)
        return Response(TaxEstimateSerializer(result).data)
