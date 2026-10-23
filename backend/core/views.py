import requests
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .gus_service import GusBirService
from . import invoice_service
from .invoice_service import InvalidInvoiceTransition
from .models import Contractor, Invoice
from .serializers import ContractorSerializer, InvoiceSerializer, RegisterSerializer


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    # Bez uwierzytelniania: wygasły token w nagłówku nie blokuje rejestracji
    authentication_classes = []


class ContractorViewSet(viewsets.ModelViewSet):
    serializer_class = ContractorSerializer

    def get_queryset(self):
        return Contractor.objects.filter(user=self.request.user).order_by("name", "id")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["get"], url_path="gus-lookup")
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


class InvoiceViewSet(viewsets.ModelViewSet):
    serializer_class = InvoiceSerializer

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

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        return self._transition(invoice_service.issue_invoice)

    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        return self._transition(invoice_service.mark_paid)

    def _transition(self, service_fn):
        try:
            invoice = service_fn(self.get_object())
        except InvalidInvoiceTransition as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(invoice).data)
