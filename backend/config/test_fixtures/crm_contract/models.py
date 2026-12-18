from django.db import models


class Customer(models.Model):
    mall_username = models.CharField(max_length=150, unique=True)
    real_name = models.CharField(max_length=100, blank=True, default="")
    member_expires_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "crm_customer"
