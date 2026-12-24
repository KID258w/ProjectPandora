from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Customer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("mall_username", models.CharField(max_length=150, unique=True)),
                ("real_name", models.CharField(blank=True, default="", max_length=100)),
                ("member_expires_on", models.DateField(blank=True, null=True)),
            ],
            options={"db_table": "crm_customer"},
        ),
    ]
