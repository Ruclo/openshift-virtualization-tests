import logging
from typing import Generator

import pytest
from kubernetes.dynamic import DynamicClient
from ocp_resources.resource import Resource
from ocp_resources.ssp import SSP
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)
from timeout_sampler import TimeoutSampler

from utilities.constants import TIMEOUT_5MIN
from utilities.hco import ResourceEditorValidateHCOReconcile

LOGGER = logging.getLogger(__name__)

COMMON_INSTANCETYPES_DEPLOYMENT_KEY = "CommonInstancetypesDeployment"
COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_ENABLED = {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: {"enabled": True}}
COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_DISABLED = {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: {"enabled": False}}
COMMON_INSTANCETYPE_VENDOR_SELECTOR = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"


def get_common_cluster_instancetypes(admin_client: DynamicClient) -> list[VirtualMachineClusterInstancetype]:
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_VENDOR_SELECTOR,
        )
    )


def get_common_cluster_preferences(admin_client: DynamicClient) -> list[VirtualMachineClusterPreference]:
    return list(
        VirtualMachineClusterPreference.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_VENDOR_SELECTOR,
        )
    )


def wait_for_common_instancetypes_absent(admin_client: DynamicClient, wait_timeout: int = TIMEOUT_5MIN) -> None:
    LOGGER.info("Waiting for common VirtualMachineClusterInstancetype resources to be removed")
    for sample in TimeoutSampler(
        wait_timeout=wait_timeout,
        sleep=5,
        func=get_common_cluster_instancetypes,
        admin_client=admin_client,
    ):
        if not sample:
            return


def wait_for_common_preferences_absent(admin_client: DynamicClient, wait_timeout: int = TIMEOUT_5MIN) -> None:
    LOGGER.info("Waiting for common VirtualMachineClusterPreference resources to be removed")
    for sample in TimeoutSampler(
        wait_timeout=wait_timeout,
        sleep=5,
        func=get_common_cluster_preferences,
        admin_client=admin_client,
    ):
        if not sample:
            return


def wait_for_common_instancetypes_present(admin_client: DynamicClient, wait_timeout: int = TIMEOUT_5MIN) -> None:
    LOGGER.info("Waiting for common VirtualMachineClusterInstancetype resources to be deployed")
    for sample in TimeoutSampler(
        wait_timeout=wait_timeout,
        sleep=5,
        func=get_common_cluster_instancetypes,
        admin_client=admin_client,
    ):
        if sample:
            return


def wait_for_common_preferences_present(admin_client: DynamicClient, wait_timeout: int = TIMEOUT_5MIN) -> None:
    LOGGER.info("Waiting for common VirtualMachineClusterPreference resources to be deployed")
    for sample in TimeoutSampler(
        wait_timeout=wait_timeout,
        sleep=5,
        func=get_common_cluster_preferences,
        admin_client=admin_client,
    ):
        if sample:
            return


@pytest.fixture(scope="class")
def disabled_common_instancetypes_deployment(
    admin_client: DynamicClient,
    hyperconverged_resource_scope_class,
) -> Generator:
    """Patch HCO CR to disable CommonInstancetypesDeployment and wait for reconciliation."""
    LOGGER.info("Disabling CommonInstancetypesDeployment in HCO CR")
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_class: {
                "spec": COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_DISABLED,
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
        admin_client=admin_client,
    ):
        wait_for_common_instancetypes_absent(admin_client=admin_client)
        wait_for_common_preferences_absent(admin_client=admin_client)
        yield


@pytest.fixture(scope="class")
def enabled_common_instancetypes_deployment(
    admin_client: DynamicClient,
    hyperconverged_resource_scope_class,
) -> Generator:
    """Patch HCO CR to enable CommonInstancetypesDeployment and wait for reconciliation."""
    LOGGER.info("Enabling CommonInstancetypesDeployment in HCO CR")
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_class: {
                "spec": COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_ENABLED,
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
        admin_client=admin_client,
    ):
        wait_for_common_instancetypes_present(admin_client=admin_client)
        wait_for_common_preferences_present(admin_client=admin_client)
        yield
