"""Android App CRM endpoints with founder and scoped employee authorization."""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.response import Response

from apps.accounts.authentication import IsActiveFounder, IsBusinessUser, has_complete_supervisor_chain
from apps.accounts.models import User
from apps.core.api import BusinessAPIView, NoStoreMixin, StandardPagination, paginated_response
from apps.tasks.services import assignable_users

from .authorization import (
    HasCrmAccess,
    filter_customer_queryset,
    has_global_access,
    require_customer_access,
    require_global_access,
    require_record_write,
)
from .serializers import (
    AppCustomerCreateInputSerializer,
    AppCustomerUpdateInputSerializer,
    AppOrderCreateInputSerializer,
    CustomerSerializer,
    CustomerFollowUpCreateInputSerializer,
    CustomerFollowUpSerializer,
    CustomerFollowUpUpdateInputSerializer,
    CrmStaffSerializer,
    CrmAccessSerializer,
    CrmAuthorizationCreateInputSerializer,
    CrmAuthorizationSerializer,
    AppOrderSerializer,
    OrderUpdateInputSerializer,
)
from .services import (
    active_crm_access_data,
    authorization_data,
    create_app_customer,
    create_crm_authorization,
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
    list_crm_authorizations,
    require_customer,
    require_followup,
    require_order,
    revoke_crm_authorization,
    update_app_customer,
    update_app_followup,
    update_app_order,
)
from .views import CUSTOMER_FILTER_PARAMETERS, ORDER_FILTER_PARAMETERS

APP_CRM_TAG = "App CRM"


class CRMAppView(NoStoreMixin, BusinessAPIView):
    """Base permission for any employee with current CRM authorization."""

    permission_classes = [IsBusinessUser, HasCrmAccess]


class AppCrmAccessView(NoStoreMixin, BusinessAPIView):
    permission_classes = [IsBusinessUser]

    @extend_schema(tags=[APP_CRM_TAG], summary="读取当前账号的 CRM 可见范围", responses=CrmAccessSerializer)
    def get(self, request):
        return Response(CrmAccessSerializer(active_crm_access_data(request.user)).data)


class AppCrmAuthorizationsView(NoStoreMixin, BusinessAPIView):
    permission_classes = [IsBusinessUser, IsActiveFounder]

    @extend_schema(
        tags=[APP_CRM_TAG], summary="创始人查询客户权限列表",
        responses=CrmAuthorizationSerializer(many=True),
    )
    def get(self, request):
        queryset = list_crm_authorizations()
        return paginated_response(
            self, request, queryset,
            lambda rows: CrmAuthorizationSerializer(
                [authorization_data(row) for row in rows], many=True,
            ).data,
        )

    @extend_schema(
        tags=[APP_CRM_TAG], summary="创始人授权员工访问 CRM",
        request=CrmAuthorizationCreateInputSerializer,
        responses={201: CrmAuthorizationSerializer},
    )
    def post(self, request):
        serializer = CrmAuthorizationCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        grant = create_crm_authorization(actor=request.user, values=serializer.validated_data)
        return Response(CrmAuthorizationSerializer(authorization_data(grant)).data, status=201)


class AppCrmAuthorizationDetailView(NoStoreMixin, BusinessAPIView):
    permission_classes = [IsBusinessUser, IsActiveFounder]

    @extend_schema(tags=[APP_CRM_TAG], summary="创始人撤销员工 CRM 权限", responses={204: None})
    def delete(self, request, authorization_id):
        revoke_crm_authorization(actor=request.user, authorization_id=authorization_id)
        return Response(status=204)


class AppCrmAssignableUserListView(CRMAppView):
    """Staff choices for CRM records, scoped independently from task assignment."""

    serializer_class = CrmStaffSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[APP_CRM_TAG],
        summary="List employees assignable to CRM records",
        parameters=[OpenApiParameter("keyword", OpenApiTypes.STR, description="Name, role, department, team, or phone")],
        responses=CrmStaffSerializer(many=True),
    )
    def get(self, request):
        if has_global_access(request.user):
            candidates = User.objects.filter(
                account_type=User.AccountType.BUSINESS,
                is_active=True,
            ).select_related("department", "team", "manager").order_by("id")
            users = [person for person in candidates if has_complete_supervisor_chain(person)]
        else:
            users = assignable_users(request.user)
            founders = User.objects.filter(
                account_type=User.AccountType.BUSINESS,
                business_role=User.Role.FOUNDER,
                is_active=True,
            ).select_related("department", "team", "manager").order_by("id")
            eligible_founders = [person for person in founders if has_complete_supervisor_chain(person)]
            founder_ids = {person.pk for person in eligible_founders}
            users = [*eligible_founders, *(person for person in users if person.pk not in founder_ids)]

        keyword = request.query_params.get("keyword", "").strip().casefold()
        if keyword:
            users = [person for person in users if any(
                keyword in (value or "").casefold()
                for value in (
                    person.display_name,
                    person.username,
                    person.business_role,
                    person.get_business_role_display(),
                    person.department.name if person.department else "",
                    person.team.name if person.team else "",
                )
            )]
        return paginated_response(
            self,
            request,
            users,
            lambda rows: CrmStaffSerializer([{
                "id": person.pk,
                "display_name": person.display_name or person.username,
                "business_role": person.business_role,
                "department_name": person.department.name if person.department else None,
                "team_name": person.team.name if person.team else None,
            } for person in rows], many=True).data,
        )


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
        queryset = filter_customer_queryset(request.user, filtered_customers(
            request.query_params, include_manual_names=True,
        ))
        return paginated_response(
            self, request, queryset,
            lambda rows: CustomerSerializer(
                [customer_data(row) for row in rows], many=True,
            ).data,
        )

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 新建手工客户档案（创始人或全局权限）",
        request=AppCustomerCreateInputSerializer, responses={201: CustomerSerializer},
    )
    def post(self, request):
        require_global_access(request.user)
        serializer = AppCustomerCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        customer = create_app_customer(serializer.validated_data, request.user)
        return Response(CustomerSerializer(customer_data(customer)).data, status=201)


class AppCustomerDetailView(CRMAppView):
    serializer_class = CustomerSerializer

    @extend_schema(tags=[APP_CRM_TAG], summary="App 查看 CRM 客户档案", responses=CustomerSerializer)
    def get(self, request, customer_id):
        require_customer_access(request.user, customer_id)
        return Response(CustomerSerializer(customer_data(require_customer(customer_id))).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 按来源编辑客户资料（创始人或全局权限）",
        request=AppCustomerUpdateInputSerializer, responses=CustomerSerializer,
    )
    def patch(self, request, customer_id):
        require_global_access(request.user)
        customer = require_customer(customer_id)
        serializer = AppCustomerUpdateInputSerializer(
            data=request.data, context={"customer": customer},
        )
        serializer.is_valid(raise_exception=True)
        updated = update_app_customer(customer, serializer.validated_data, request.user)
        return Response(CustomerSerializer(customer_data(updated)).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 永久删除客户档案及关联数据（创始人或全局权限）",
        responses={204: None},
    )
    def delete(self, request, customer_id):
        require_global_access(request.user)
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
        require_customer_access(request.user, customer_id)
        customer = require_customer(customer_id)
        queryset = customer.follow_ups.select_related("created_by").order_by("-followed_up_at", "-id")
        return paginated_response(
            self, request, queryset,
            lambda rows: CustomerFollowUpSerializer(rows, many=True).data,
        )

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 创建客户跟进记录（任一客户权限）",
        request=CustomerFollowUpCreateInputSerializer,
        responses={201: CustomerFollowUpSerializer},
    )
    def post(self, request, customer_id):
        require_customer_access(request.user, customer_id)
        customer = require_customer(customer_id)
        serializer = CustomerFollowUpCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        followup = create_app_followup(customer, serializer.validated_data, request.user)
        followup = require_followup(customer.pk, followup.pk)
        return Response(CustomerFollowUpSerializer(followup).data, status=201)


class AppCustomerFollowUpDetailView(CRMAppView):
    serializer_class = CustomerFollowUpSerializer

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 编辑本人创建的跟进记录或任一全局记录",
        request=CustomerFollowUpUpdateInputSerializer,
        responses=CustomerFollowUpSerializer,
    )
    def patch(self, request, customer_id, followup_id):
        followup = require_followup(customer_id, followup_id)
        require_customer_access(request.user, customer_id)
        require_record_write(request.user, followup)
        serializer = CustomerFollowUpUpdateInputSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_app_followup(followup, serializer.validated_data, request.user)
        updated = require_followup(customer_id, updated.pk)
        return Response(CustomerFollowUpSerializer(updated).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 删除本人创建的跟进记录或任一全局记录",
        responses={204: None},
    )
    def delete(self, request, customer_id, followup_id):
        followup = require_followup(customer_id, followup_id)
        require_customer_access(request.user, customer_id)
        require_record_write(request.user, followup)
        delete_app_followup(followup, request.user)
        return Response(status=204)


class AppCustomerOrderCollectionView(CRMAppView):
    serializer_class = AppOrderSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 查看客户线上订单",
        parameters=ORDER_FILTER_PARAMETERS,
        responses=AppOrderSerializer(many=True),
    )
    def get(self, request, customer_id):
        require_customer_access(request.user, customer_id)
        customer = require_customer(customer_id)
        queryset = filtered_orders(
            request.query_params,
            customer.online_orders.select_related("customer", "created_by"),
        )
        return paginated_response(
            self, request, queryset,
            lambda rows: AppOrderSerializer([order_data(row) for row in rows], many=True).data,
        )

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 为当前获授权客户单条录入线上订单",
        description=(
            "客户 ID 由路径确定，不接受正文覆盖。必填订单编号、商品信息、订单金额、实付金额、"
            "订单状态、支付状态和下单时间；重复订单编号返回 409。"
        ),
        request=AppOrderCreateInputSerializer,
        responses={201: AppOrderSerializer, 409: AppOrderSerializer},
    )
    def post(self, request, customer_id):
        require_customer_access(request.user, customer_id)
        customer = require_customer(customer_id)
        serializer = AppOrderCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = create_app_order(customer, serializer.validated_data, request.user)
        return Response(AppOrderSerializer(order_data(order)).data, status=201)


class AppOrderDetailView(CRMAppView):
    serializer_class = AppOrderSerializer

    @extend_schema(tags=[APP_CRM_TAG], summary="App 查看线上订单详情", responses=AppOrderSerializer)
    def get(self, request, order_id):
        order = require_order(order_id)
        require_customer_access(request.user, order.customer_id)
        return Response(AppOrderSerializer(order_data(order)).data)

    @extend_schema(
        tags=[APP_CRM_TAG], summary="App 编辑本人创建的线上订单或任一全局订单",
        request=OrderUpdateInputSerializer, responses=AppOrderSerializer,
    )
    def patch(self, request, order_id):
        order = require_order(order_id)
        require_customer_access(request.user, order.customer_id)
        require_record_write(request.user, order)
        serializer = OrderUpdateInputSerializer(instance=order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_app_order(order, serializer.validated_data, request.user)
        return Response(AppOrderSerializer(order_data(updated)).data)

    @extend_schema(tags=[APP_CRM_TAG], summary="App 删除本人创建的线上订单或任一全局订单", responses={204: None})
    def delete(self, request, order_id):
        order = require_order(order_id)
        require_customer_access(request.user, order.customer_id)
        require_record_write(request.user, order)
        delete_app_order(order, request.user)
        return Response(status=204)
