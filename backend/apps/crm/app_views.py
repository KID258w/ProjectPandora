"""Android App CRM 接口：仅启用的创始人可查询和维护。"""
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.accounts.authentication import IsActiveFounder, IsBusinessUser
from apps.core.api import BusinessAPIView, NoStoreMixin, StandardPagination, paginated_response

from .serializers import (
    AppCustomerCreateInputSerializer,
    AppCustomerUpdateInputSerializer,
    AppOrderCreateInputSerializer,
    CustomerSerializer,
    CustomerFollowUpCreateInputSerializer,
    CustomerFollowUpSerializer,
    CustomerFollowUpUpdateInputSerializer,
    OrderSerializer,
    OrderUpdateInputSerializer,
)
from .services import (
    create_app_customer,
    create_app_followup,
    create_app_order,
    customer_data,
    delete_app_customer,
    delete_app_followup,
    delete_app_order,
    filtered_customers,
    filtered_orders,
    followup_data,
    order_data,
    require_customer,
    require_followup,
    require_order,
    update_app_customer,
    update_app_followup,
    update_app_order,
)
from .views import CUSTOMER_FILTER_PARAMETERS, ORDER_FILTER_PARAMETERS

APP_CRM_TAG = "App CRM"


class CRMAppView(NoStoreMixin, BusinessAPIView):
    """App CRM 数据只允许启用的创始人读取和维护。"""

    permission_classes = [IsBusinessUser, IsActiveFounder]


class AppCustomerListView(CRMAppView):
    serializer_class = CustomerSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 查询 CRM 客户列表",
        description="与 Web 使用相同的关键词和会员筛选。实名筛选把必填手工姓名的 App 客户归入已登记姓名组。",
        parameters=CUSTOMER_FILTER_PARAMETERS,
        responses=CustomerSerializer(many=True),
    )
    def get(self, request):
        queryset = filtered_customers(
            request.query_params, include_manual_names=True,
        )
        return paginated_response(
            self, request, queryset,
            lambda rows: CustomerSerializer(
                [customer_data(row) for row in rows], many=True,
            ).data,
        )

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 新建手工客户档案（仅创始人）",
        request=AppCustomerCreateInputSerializer, responses={201: CustomerSerializer},
    )
    def post(self, request):
        serializer = AppCustomerCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        customer = create_app_customer(serializer.validated_data, request.user)
        return Response(CustomerSerializer(customer_data(customer)).data, status=201)


class AppCustomerDetailView(CRMAppView):
    serializer_class = CustomerSerializer

    @extend_schema(tags=[APP_CRM_TAG], summary="App 查看 CRM 客户档案", responses=CustomerSerializer)
    def get(self, request, customer_id):
        return Response(CustomerSerializer(customer_data(require_customer(customer_id))).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 按来源编辑客户资料（仅创始人）",
        request=AppCustomerUpdateInputSerializer, responses=CustomerSerializer,
    )
    def patch(self, request, customer_id):
        customer = require_customer(customer_id)
        serializer = AppCustomerUpdateInputSerializer(
            data=request.data, context={"customer": customer},
        )
        serializer.is_valid(raise_exception=True)
        updated = update_app_customer(customer, serializer.validated_data, request.user)
        return Response(CustomerSerializer(customer_data(updated)).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 永久删除客户档案及关联数据（仅创始人）",
        responses={204: None},
    )
    def delete(self, request, customer_id):
        customer = require_customer(customer_id)
        delete_app_customer(customer, request.user)
        return Response(status=204)


class AppCustomerFollowUpCollectionView(CRMAppView):
    serializer_class = CustomerFollowUpSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 查看客户跟进记录",
        responses=CustomerFollowUpSerializer(many=True),
    )
    def get(self, request, customer_id):
        customer = require_customer(customer_id)
        queryset = customer.follow_ups.select_related("created_by").order_by("-followed_up_at", "-id")
        return paginated_response(
            self, request, queryset,
            lambda rows: CustomerFollowUpSerializer(rows, many=True).data,
        )

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 创建客户跟进记录（仅创始人）",
        request=CustomerFollowUpCreateInputSerializer,
        responses={201: CustomerFollowUpSerializer},
    )
    def post(self, request, customer_id):
        customer = require_customer(customer_id)
        serializer = CustomerFollowUpCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        followup = create_app_followup(customer, serializer.validated_data, request.user)
        followup = require_followup(customer.pk, followup.pk)
        return Response(CustomerFollowUpSerializer(followup).data, status=201)


class AppCustomerFollowUpDetailView(CRMAppView):
    serializer_class = CustomerFollowUpSerializer

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 编辑客户跟进记录（仅创始人）",
        request=CustomerFollowUpUpdateInputSerializer,
        responses=CustomerFollowUpSerializer,
    )
    def patch(self, request, customer_id, followup_id):
        followup = require_followup(customer_id, followup_id)
        serializer = CustomerFollowUpUpdateInputSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_app_followup(followup, serializer.validated_data, request.user)
        updated = require_followup(customer_id, updated.pk)
        return Response(CustomerFollowUpSerializer(updated).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 永久删除单条客户跟进记录（仅创始人）",
        responses={204: None},
    )
    def delete(self, request, customer_id, followup_id):
        followup = require_followup(customer_id, followup_id)
        delete_app_followup(followup, request.user)
        return Response(status=204)


class AppCustomerOrderCollectionView(CRMAppView):
    serializer_class = OrderSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 查看客户线上订单",
        parameters=ORDER_FILTER_PARAMETERS,
        responses=OrderSerializer(many=True),
    )
    def get(self, request, customer_id):
        customer = require_customer(customer_id)
        queryset = filtered_orders(
            request.query_params,
            customer.online_orders.select_related("customer"),
        )
        return paginated_response(
            self, request, queryset,
            lambda rows: OrderSerializer([order_data(row) for row in rows], many=True).data,
        )

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 为当前客户单条录入线上订单（仅创始人）",
        description=(
            "客户 ID 由路径确定，不接受正文覆盖。必填订单编号、商品信息、订单金额、实付金额、"
            "订单状态、支付状态和下单时间；重复订单编号返回 409。"
        ),
        request=AppOrderCreateInputSerializer,
        responses={201: OrderSerializer, 409: OrderSerializer},
    )
    def post(self, request, customer_id):
        customer = require_customer(customer_id)
        serializer = AppOrderCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = create_app_order(customer, serializer.validated_data, request.user)
        return Response(OrderSerializer(order_data(order)).data, status=201)


class AppOrderDetailView(CRMAppView):
    serializer_class = OrderSerializer

    @extend_schema(tags=[APP_CRM_TAG], summary="App 查看线上订单详情", responses=OrderSerializer)
    def get(self, request, order_id):
        return Response(OrderSerializer(order_data(require_order(order_id))).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 修改线上订单（仅创始人）",
        request=OrderUpdateInputSerializer, responses=OrderSerializer,
    )
    def patch(self, request, order_id):
        order = require_order(order_id)
        serializer = OrderUpdateInputSerializer(instance=order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_app_order(order, serializer.validated_data, request.user)
        return Response(OrderSerializer(order_data(updated)).data)

    @extend_schema(tags=[APP_CRM_TAG], summary="App 删除线上订单（仅创始人）", responses={204: None})
    def delete(self, request, order_id):
        order = require_order(order_id)
        delete_app_order(order, request.user)
        return Response(status=204)
