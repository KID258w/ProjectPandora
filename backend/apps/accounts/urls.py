from django.urls import path
from . import api_views as views
from . import contract_views

urlpatterns = [
    path("admin/auth/token/", views.AdminLoginView.as_view()),
    path("admin/auth/token/refresh/", views.AdminRefreshView.as_view()),
    path("admin/me/", views.AdminMeView.as_view()),
    path("admin/dashboard/", views.DashboardView.as_view()),
    path("admin/departments/", views.DepartmentListView.as_view()),
    path("admin/departments/<int:pk>/", views.DepartmentDetailView.as_view()),
    path("admin/teams/", views.TeamListView.as_view()),
    path("admin/teams/<int:pk>/", views.TeamDetailView.as_view()),
    path("admin/users/", views.UserListView.as_view()),
    path("admin/users/<int:pk>/", views.UserDetailView.as_view()),
    path("admin/employee-contract-recognition/", contract_views.EmployeeContractRecognitionView.as_view()),
    path("admin/users/<int:user_id>/contracts/", contract_views.EmployeeContractArchiveView.as_view()),
    path("admin/users/<int:user_id>/contracts/<int:contract_id>/", contract_views.EmployeeContractEditView.as_view()),
    path("admin/users/<int:user_id>/contracts/<int:contract_id>/files/<int:file_id>/preview-url/",
         contract_views.EmployeeContractFileURLView.as_view(inline=True)),
    path("admin/users/<int:user_id>/contracts/<int:contract_id>/files/<int:file_id>/download-url/",
         contract_views.EmployeeContractFileURLView.as_view()),
    path("admin/audit-logs/", views.AuditLogListView.as_view()),
    path("admin/app-operation-logs/", views.AppOperationLogListView.as_view()),
    path("admin/app-operation-logs/<int:pk>/", views.AppOperationLogDetailView.as_view()),
    path("app/auth/token/", views.AppLoginView.as_view()),
    path("app/auth/token/refresh/", views.AppRefreshView.as_view()),
    path("app/me/", views.AppMeView.as_view()),
    path("app/me/avatar/", views.AppProfileAvatarView.as_view()),
    path("app/me/password/", views.AppPasswordChangeView.as_view()),
]
