"""Android App CRM 读取接口与创始人单条线上订单录入接口。"""
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.accounts.authentication import IsActiveFounder, IsBusinessUser
from apps.core.api import BusinessAPIView, NoStoreMixin, StandardPagination, paginated_response

from .serializers import (
    AppOrderCreateInputSerializer,
    CustomerSerializer,
    OrderSerializer,
)
from .services import (
    create_app_order,
    customer_data,
    filtered_customers,
    filtered_orders,
    order_data,
    require_customer,
)
from .views import CUSTOMER_FILTER_PARAMETERS, ORDER_FILTER_PARAMETERS

APP_CRM_TAG = "App CRM"


class CRMAppView(NoStoreMixin, BusinessAPIView):
    """App CRM 基类：所有已认证业务账号可读，含个人数据禁止缓存。"""


class AppCustomerListView(CRMAppView):
    serializer_class = CustomerSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 查询 CRM 客户列表",
        description="与 Web 使用相同的关键词、会员和实名筛选，以及实名优先排序。",
        parameters=CUSTOMER_FILTER_PARAMETERS,
        responses=CustomerSerializer(many=True),
    )
    def get(self, request):
        queryset = filtered_customers(request.query_params)
        return paginated_response(
            self, request, queryset,
            lambda rows: CustomerSerializer(
                [customer_data(row) for row in rows], many=True,
            ).data,
        )


class AppCustomerDetailView(CRMAppView):
    serializer_class = CustomerSerializer

    @extend_schema(tags=[APP_CRM_TAG], summary="App 查看 CRM 客户档案", responses=CustomerSerializer)
    def get(self, request, customer_id):
        return Response(CustomerSerializer(customer_data(require_customer(customer_id))).data)


class AppCustomerOrderCollectionView(CRMAppView):
    serializer_class = OrderSerializer
    pagination_class = StandardPagination

    def get_permissions(self):
        permissions = [IsBusinessUser()]
        if self.request.method == "POST":
            permissions.append(IsActiveFounder())
        return permissions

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
