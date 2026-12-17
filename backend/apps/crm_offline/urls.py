from django.urls import path

from . import views


urlpatterns = [
    path("eligible-customers/", views.EligibleCustomerListView.as_view(), name="crm-eligible-customers"),
    path("offline-businesses/", views.OfflineBusinessListView.as_view(), name="crm-offline-businesses"),
    path(
        "customers/<int:customer_id>/offline-businesses/",
        views.CustomerOfflineBusinessListView.as_view(),
        name="crm-customer-offline-businesses",
    ),
    path(
        "offline-businesses/<int:business_id>/",
        views.OfflineBusinessDetailView.as_view(),
        name="crm-offline-business",
    ),
    path(
        "offline-businesses/<int:business_id>/customers/<int:customer_id>/",
        views.CustomerDetailView.as_view(),
        name="crm-offline-customer-detail",
    ),
]
