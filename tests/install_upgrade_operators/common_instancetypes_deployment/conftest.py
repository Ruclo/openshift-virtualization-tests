import logging

import pytest
from ocp_resources.resource import Resource
from ocp_resources.ssp import SSP
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)
from timeout_sampler import TimeoutSampler

from utilities.constants import TIMEOUT_5MIN, TIMEOUT_10SEC
from utilities.hco import ResourceEditorValidateHCOReconcile

LOGGER = logging.getLogger(__name__)

COMMON_INSTANCETYPE_LABEL_SELECTOR = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"
COMMON_INSTANCETYPES_DEPLOYMENT_KEY = "CommonInstancetypesDeployment"
COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED_SPEC = {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: {"enabled": False}}
COMMON_INSTANCETYPES_DEPLOYMENT_ENABLED_SPEC = {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: {"enabled": True}}


def get_common_cluster_instancetypes(admin_client):
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_LABEL_SELECTOR,
        )
    )


def get_common_cluster_preferences(admin_client):
    return list(
        VirtualMachineClusterPreference.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_LABEL_SELECTOR,
        )
    )


def wait_for_common_instancetypes_removed(admin_client):
    LOGGER.info("Waiting for common instancetypes to be removed from cluster.")
    for sample in TimeoutSampler(
        wait_timeout=TIMEOUT_5MIN,
        sleep=TIMEOUT_10SEC,
        func=get_common_cluster_instancetypes,
        admin_client=admin_client,
    ):
        if not sample:
            break


def wait_for_common_instancetypes_deployed(admin_client):
    LOGGER.info("Waiting for common instancetypes to be deployed in cluster.")
    for sample in TimeoutSampler(
        wait_timeout=TIMEOUT_5MIN,
        sleep=TIMEOUT_10SEC,
        func=get_common_cluster_instancetypes,
        admin_client=admin_client,
    ):
        if sample:
            break


@pytest.fixture()
def disabled_common_instancetypes_deployment(hyperconverged_resource_scope_function):
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED_SPEC
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
    ):
        yield
