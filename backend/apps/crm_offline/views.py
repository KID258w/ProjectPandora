from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response

from apps.accounts.authentication import IsBusinessUser
from apps.core.api import BusinessAPIView, NoStoreMixin, StandardPagination
from apps.crm.authorization import HasCrmAccess, require_customer_access, require_global_access

from .serializers import (
    CustomerDetailFields,
    CustomerDetailSerializer,
    CustomerCandidateSerializer,
    OfflineBusinessInput,
    OfflineBusinessPatch,
    OfflineBusinessSerializer,
)
from .services import (
    change_customer_detail,
    customer_model,
    delete_offline_business,
    customer_candidates,
    offline_businesses,
    save_offline_business,
)


class CrmOfflineView(NoStoreMixin, BusinessAPIView):
    permission_classes = [IsBusinessUser, HasCrmAccess]
    pagination_class = None


class OfflineBusinessListView(CrmOfflineView, generics.ListAPIView):
    serializer_class = OfflineBusinessSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        return offline_businesses(user=self.request.user)

    @extend_schema(
        summary="登记线下业务",
        request=OfflineBusinessInput,
        responses={201: OfflineBusinessSerializer},
    )
    def post(self, request, customer_id=None):
        serializer = OfflineBusinessInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        business = save_offline_business(
            actor=request.user, values=serializer.validated_data, profile_customer_id=customer_id,
        )
        return Response(self.get_serializer(business).data, status=status.HTTP_201_CREATED)


class CustomerOfflineBusinessListView(OfflineBusinessListView):
    def get_queryset(self):
        customer_id = self.kwargs["customer_id"]
        require_customer_access(self.request.user, customer_id)
        get_object_or_404(customer_model(), pk=customer_id)
        return offline_businesses(customer_id, user=self.request.user)

    @extend_schema(
        summary="从当前客户档案登记线下业务",
        request=OfflineBusinessInput,
        responses={201: OfflineBusinessSerializer},
    )
    def post(self, request, customer_id):
        return super().post(request, customer_id)


class OfflineBusinessDetailView(CrmOfflineView, generics.RetrieveAPIView):
    serializer_class = OfflineBusinessSerializer
    lookup_url_kwarg = "business_id"

    def get_queryset(self):
        return offline_businesses(user=self.request.user)

    @extend_schema(summary="修改线下业务", request=OfflineBusinessPatch, responses=OfflineBusinessSerializer)
    def patch(self, request, business_id):
        serializer = OfflineBusinessPatch(data=request.data)
        serializer.is_valid(raise_exception=True)
        business = save_offline_business(actor=request.user, business_id=business_id, values=serializer.validated_data)
        return Response(self.get_serializer(business).data)

    @extend_schema(summary="删除整条线下业务", responses={204: None})
    def delete(self, request, business_id):
        delete_offline_business(actor=request.user, business_id=business_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerDetailView(CrmOfflineView):
    serializer_class = CustomerDetailSerializer

    @extend_schema(summary="修改一位客户的线下业务明细", request=CustomerDetailFields)
    def patch(self, request, business_id, customer_id):
        serializer = CustomerDetailFields(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        link = change_customer_detail(
            actor=request.user, business_id=business_id, customer_id=customer_id,
            values=serializer.validated_data,
        )
        return Response(self.get_serializer(link).data)

    @extend_schema(summary="移除一位客户的线下业务关联", responses={204: None})
    def delete(self, request, business_id, customer_id):
        change_customer_detail(actor=request.user, business_id=business_id, customer_id=customer_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerCandidateListView(CrmOfflineView, generics.ListAPIView):
    serializer_class = CustomerCandidateSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        require_global_access(self.request.user)
        return customer_candidates(self.request.query_params.get("keyword", "").strip())

    @extend_schema(
        summary="搜索线下业务可关联的客户",
        parameters=[OpenApiParameter("keyword", str, description="按姓名、商城用户名或手机号搜索。")],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)
