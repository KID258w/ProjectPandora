from django.urls import path

from . import views

urlpatterns = [
    path("admin/crm/customers/", views.CustomerListView.as_view()),
    path("admin/crm/customers/<int:customer_id>/", views.CustomerDetailView.as_view()),
    path("admin/crm/customers/<int:customer_id>/orders/", views.CustomerOrderListView.as_view()),
    path("admin/crm/orders/import/", views.OrderImportView.as_view()),
    path("admin/crm/orders/<int:order_id>/", views.OrderDetailView.as_view()),
]
