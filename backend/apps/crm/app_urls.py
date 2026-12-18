from django.urls import path

from . import app_views

urlpatterns = [
    path("crm/customers/", app_views.AppCustomerListView.as_view()),
    path("crm/customers/<int:customer_id>/", app_views.AppCustomerDetailView.as_view()),
    path("crm/customers/<int:customer_id>/orders/", app_views.AppCustomerOrderCollectionView.as_view()),
]
