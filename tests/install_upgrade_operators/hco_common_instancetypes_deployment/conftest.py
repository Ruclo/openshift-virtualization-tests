"""
Fixtures for common-instancetypes deployment configuration tests.

Provides fixtures for managing HCO CR commonInstancetypesDeployment field state.
"""

import logging
from typing import Generator

import pytest
from kubernetes.dynamic import DynamicClient
from ocp_resources.resource import Resource
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)

from utilities.hco import ResourceEditorValidateHCOReconcile

LOGGER = logging.getLogger(__name__)

COMMON_INSTANCETYPES_DEPLOYMENT_KEY = "commonInstancetypesDeployment"
COMMON_INSTANCETYPES_DEPLOYMENT_ENABLED = "Enabled"
COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED = "Disabled"
COMMON_INSTANCETYPE_VENDOR_LABEL = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"


@pytest.fixture()
def common_instancetypes_list(admin_client: DynamicClient) -> list[VirtualMachineClusterInstancetype]:
    """Returns the current list of common VirtualMachineClusterInstancetype resources."""
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_VENDOR_LABEL,
        )
    )


@pytest.fixture()
def disabled_common_instancetypes_deployment(
    admin_client,
    hco_namespace,
    hyperconverged_resource_scope_function,
) -> Generator[None, None, None]:
    """Disables commonInstancetypesDeployment on HCO CR and restores it after the test."""
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED}
            }
        },
        wait_for_reconcile_post_update=True,
    ):
        LOGGER.info("commonInstancetypesDeployment set to Disabled")
        yield
    LOGGER.info("commonInstancetypesDeployment restored to previous value")
