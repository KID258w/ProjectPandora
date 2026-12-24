from django.urls import path

from . import app_views

urlpatterns = [
    path("crm/access/", app_views.AppCrmAccessView.as_view()),
    path("crm/assignable-users/", app_views.AppCrmAssignableUserListView.as_view()),
    path("crm/authorizations/", app_views.AppCrmAuthorizationsView.as_view()),
    path(
        "crm/authorizations/<int:authorization_id>/",
        app_views.AppCrmAuthorizationDetailView.as_view(),
    ),
    path("crm/customers/", app_views.AppCustomerListView.as_view()),
    path("crm/customers/<int:customer_id>/", app_views.AppCustomerDetailView.as_view()),
    path(
        "crm/customers/<int:customer_id>/follow-ups/",
        app_views.AppCustomerFollowUpCollectionView.as_view(),
    ),
    path(
        "crm/customers/<int:customer_id>/follow-ups/<int:followup_id>/",
        app_views.AppCustomerFollowUpDetailView.as_view(),
    ),
    path("crm/customers/<int:customer_id>/orders/", app_views.AppCustomerOrderCollectionView.as_view()),
    path("crm/orders/<int:order_id>/", app_views.AppOrderDetailView.as_view()),
]
