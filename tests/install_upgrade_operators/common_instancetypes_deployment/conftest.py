"""
Pytest conftest file for common instancetypes deployment tests
"""

import logging

import pytest
from ocp_resources.resource import Resource, ResourceEditor
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)
from timeout_sampler import TimeoutExpiredError, TimeoutSampler

from utilities.constants import TIMEOUT_5MIN, TIMEOUT_5SEC
from utilities.hco import (
    ResourceEditorValidateHCOReconcile,
    wait_for_hco_conditions,
)

LOGGER = logging.getLogger(__name__)

COMMON_INSTANCETYPE_SELECTOR = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"
COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY = "commonInstancetypesDeployment"


@pytest.fixture(scope="function")
def common_instancetypes_list(unprivileged_client):
    """
    Get list of common instance types deployed in the cluster.

    Returns:
        list: List of VirtualMachineClusterInstancetype objects with vendor=redhat.com label
    """
    return list(
        VirtualMachineClusterInstancetype.get(
            client=unprivileged_client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )


@pytest.fixture(scope="function")
def common_preferences_list(unprivileged_client):
    """
    Get list of common preferences deployed in the cluster.

    Returns:
        list: List of VirtualMachineClusterPreference objects with vendor=redhat.com label
    """
    return list(
        VirtualMachineClusterPreference.get(
            client=unprivileged_client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )


@pytest.fixture(scope="function")
def disabled_common_instancetypes_deployment(
    admin_client,
    hco_namespace,
    hyperconverged_resource_scope_function,
):
    """
    Temporarily disable common instancetypes deployment via HCO CR and restore after test.

    Yields:
        HyperConverged: The HyperConverged resource with commonInstancetypesDeployment disabled
    """
    LOGGER.info("Disabling common instancetypes deployment via HCO CR")
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY: "Disabled"}
            }
        },
        list_resource_reconcile=[],
        wait_for_reconcile_post_update=True,
        admin_client=admin_client,
        hco_namespace=hco_namespace.name,
    ):
        wait_for_common_instancetypes_deleted(unprivileged_client=admin_client)
        yield hyperconverged_resource_scope_function
    # After yield, the context manager restores the original state
    LOGGER.info("Common instancetypes deployment restored to original state")


@pytest.fixture(scope="function")
def enabled_common_instancetypes_deployment(
    admin_client,
    hco_namespace,
    hyperconverged_resource_scope_function,
):
    """
    Temporarily enable common instancetypes deployment via HCO CR and restore after test.

    Yields:
        HyperConverged: The HyperConverged resource with commonInstancetypesDeployment enabled
    """
    LOGGER.info("Enabling common instancetypes deployment via HCO CR")
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY: "Enabled"}
            }
        },
        list_resource_reconcile=[],
        wait_for_reconcile_post_update=True,
        admin_client=admin_client,
        hco_namespace=hco_namespace.name,
    ):
        wait_for_common_instancetypes_deployed(unprivileged_client=admin_client)
        yield hyperconverged_resource_scope_function
    # After yield, the context manager restores the original state
    LOGGER.info("Common instancetypes deployment restored to original state")


def wait_for_common_instancetypes_deleted(unprivileged_client):
    """
    Wait for all common instancetypes to be deleted from the cluster.

    Args:
        unprivileged_client (DynamicClient): Dynamic client object

    Raises:
        TimeoutExpiredError: If instancetypes are not deleted within timeout
    """
    LOGGER.info("Waiting for common instancetypes to be deleted")
    sample = None
    try:
        for sample in TimeoutSampler(
            wait_timeout=TIMEOUT_5MIN,
            sleep=TIMEOUT_5SEC,
            func=lambda: list(
                VirtualMachineClusterInstancetype.get(
                    client=unprivileged_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            ),
        ):
            if not sample:
                LOGGER.info("All common instancetypes have been deleted")
                return
    except TimeoutExpiredError:
        LOGGER.error(f"Common instancetypes still present after timeout: {[it.name for it in sample]}")
        raise


def wait_for_common_instancetypes_deployed(unprivileged_client):
    """
    Wait for at least one common instancetype to be deployed in the cluster.

    Args:
        unprivileged_client (DynamicClient): Dynamic client object

    Raises:
        TimeoutExpiredError: If no instancetypes are deployed within timeout
    """
    LOGGER.info("Waiting for common instancetypes to be deployed")
    sample = None
    try:
        for sample in TimeoutSampler(
            wait_timeout=TIMEOUT_5MIN,
            sleep=TIMEOUT_5SEC,
            func=lambda: list(
                VirtualMachineClusterInstancetype.get(
                    client=unprivileged_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            ),
        ):
            if sample:
                LOGGER.info(f"Common instancetypes deployed: {len(sample)} found")
                return
    except TimeoutExpiredError:
        LOGGER.error("No common instancetypes found after timeout")
        raise


def set_common_instancetypes_deployment_spec(
    admin_client,
    hco_namespace,
    hyperconverged_resource,
    value,
):
    """
    Set the commonInstancetypesDeployment spec field in HCO CR.

    Args:
        admin_client (DynamicClient): Dynamic client object
        hco_namespace (Namespace): HCO namespace object
        hyperconverged_resource (HyperConverged): HyperConverged resource object
        value (str): Value to set (Enabled or Disabled)
    """
    LOGGER.info(f"Setting commonInstancetypesDeployment to {value}")
    editor = ResourceEditor(
        patches={hyperconverged_resource: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY: value}}}
    )
    editor.update(backup_resources=True)
    wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)
