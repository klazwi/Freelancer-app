from rest_framework.routers import DefaultRouter

from .views import ContractorViewSet, InvoiceViewSet

router = DefaultRouter()
router.register("contractors", ContractorViewSet, basename="contractor")
router.register("invoices", InvoiceViewSet, basename="invoice")

urlpatterns = router.urls
