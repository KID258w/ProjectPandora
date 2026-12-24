from django.urls import path

from . import views


urlpatterns = [
    path("customer-candidates/", views.CustomerCandidateListView.as_view(), name="crm-customer-candidates"),
    path("eligible-customers/", views.CustomerCandidateListView.as_view(), name="crm-customer-candidates-legacy"),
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
