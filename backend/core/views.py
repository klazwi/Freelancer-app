import requests
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .gus_service import GusBirService
from .models import Contractor, Invoice
from .serializers import ContractorSerializer, InvoiceSerializer


class ContractorViewSet(viewsets.ModelViewSet):
    serializer_class = ContractorSerializer

    def get_queryset(self):
        return Contractor.objects.filter(user=self.request.user)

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
        return Invoice.objects.filter(user=self.request.user).select_related("contractor")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
