"""Exercise offline CRM against the customer contract until the orders app is installed."""

from .settings import *  # noqa: F403
from .settings import CRM_OFFLINE_APP, DATABASES, INSTALLED_APPS


if CRM_OFFLINE_APP not in INSTALLED_APPS:
    INSTALLED_APPS = [
        *INSTALLED_APPS,
        "config.test_fixtures.crm_contract.apps.CrmContractConfig",
        CRM_OFFLINE_APP,
    ]

# Isolate the fixture schema from the developer's database, even when SQLITE_PATH is set.
DATABASES = {"default": {**DATABASES["default"], "NAME": ":memory:"}}
