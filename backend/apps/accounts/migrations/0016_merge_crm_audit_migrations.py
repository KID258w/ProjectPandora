from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0015_alter_adminauditlog_module_and_more"),
        ("accounts", "0015_alter_appoperationauditlog_module"),
    ]

    operations = [
        migrations.AlterField(
            model_name="adminauditlog",
            name="module",
            field=models.CharField(
                choices=[
                    ("users", "用户"),
                    ("departments", "部门"),
                    ("teams", "团队"),
                    ("company_items", "公司重要事项"),
                    ("employee_contracts", "员工合同"),
                    ("crm", "CRM 客户与订单"),
                ],
                max_length=24,
            ),
        ),
        migrations.AlterField(
            model_name="appoperationauditlog",
            name="module",
            field=models.CharField(
                choices=[
                    ("auth", "登录"),
                    ("profile", "个人资料"),
                    ("tasks", "任务"),
                    ("logs", "日志"),
                    ("tags", "标签"),
                    ("crm", "客户与业务"),
                ],
                max_length=16,
            ),
        ),
    ]
