import logging

import pytest
from ocp_resources.resource import Resource
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)

from utilities.hco import (
    ResourceEditorValidateHCOReconcile,
)

LOGGER = logging.getLogger(__name__)

COMMON_INSTANCETYPES_DEPLOYMENT_KEY = "commonInstancetypesDeployment"
COMMON_INSTANCETYPES_DEPLOYMENT_ENABLED = "Enabled"
COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED = "Disabled"
COMMON_INSTANCETYPE_LABEL_SELECTOR = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"


@pytest.fixture()
def disabled_common_instancetypes_deployment(
    admin_client,
    hco_namespace,
    hyperconverged_resource_scope_function,
):
    """Disables common instancetypes deployment via HCO CR and restores it after the test."""
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED}
            }
        },
        list_resource_reconcile=[],
        wait_for_reconcile_post_update=True,
    ):
        LOGGER.info("Common instancetypes deployment disabled.")
        yield


@pytest.fixture()
def common_cluster_instancetypes(admin_client):
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_LABEL_SELECTOR,
        )
    )


@pytest.fixture()
def common_cluster_preferences(admin_client):
    return list(
        VirtualMachineClusterPreference.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_LABEL_SELECTOR,
        )
    )
