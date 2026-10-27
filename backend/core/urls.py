from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ContractorViewSet,
    DashboardSummaryView,
    ExpenseViewSet,
    InvoiceViewSet,
    SellerProfileView,
    TaxEstimateView,
)

router = DefaultRouter()
router.register("contractors", ContractorViewSet, basename="contractor")
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("expenses", ExpenseViewSet, basename="expense")

urlpatterns = [
    path("profile/", SellerProfileView.as_view(), name="seller-profile"),
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("dashboard/tax-estimate/", TaxEstimateView.as_view(), name="dashboard-tax-estimate"),
    *router.urls,
]
