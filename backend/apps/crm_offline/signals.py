from django.db.models.signals import post_delete, pre_delete
from django.dispatch import receiver

from .models import OfflineBusiness, OfflineBusinessCustomer
from .services import delete_orphaned_businesses


@receiver(pre_delete, sender="crm.Customer")
def lock_customer_businesses(sender, instance, using, **kwargs):
    # Django runs deletion signals inside the collector transaction.
    list(sender.objects.using(using).filter(pk=instance.pk).select_for_update().values_list("pk", flat=True))
    links = OfflineBusinessCustomer.objects.using(using).filter(customer=instance)
    instance.offline_business_ids = list(
        OfflineBusiness.objects.using(using).filter(pk__in=links.values("business_id"))
        .order_by("pk").select_for_update().values_list("pk", flat=True)
    )


@receiver(post_delete, sender="crm.Customer")
def remove_customer_orphans(sender, instance, using, **kwargs):
    delete_orphaned_businesses(instance.offline_business_ids, using=using)
