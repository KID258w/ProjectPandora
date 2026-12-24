from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.accounts.models import User


class FounderWritesOnly(BasePermission):
    message = "仅创始人可修改 App CRM 数据。"

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or request.user.business_role == User.Role.FOUNDER
