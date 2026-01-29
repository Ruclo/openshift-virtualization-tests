"""
Tests for CommonInstancetypesDeployment HCO feature.

This module tests the ability to enable/disable common-instancetypes
deployment via the HyperConverged CR spec.commonInstancetypesDeployment field.
"""

import logging

import pytest
from ocp_resources.resource import Resource
from ocp_resources.ssp import SSP
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from timeout_sampler import TimeoutExpiredError, TimeoutSampler

from utilities.constants import TIMEOUT_5MIN
from utilities.hco import ResourceEditorValidateHCOReconcile

pytestmark = [pytest.mark.sno, pytest.mark.post_upgrade]
LOGGER = logging.getLogger(__name__)
COMMON_INSTANCETYPE_SELECTOR = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"


def get_common_instancetypes(admin_client):
    """
    Get all common-instancetypes resources.

    Args:
        admin_client: DynamicClient instance

    Returns:
        list: List of VirtualMachineClusterInstancetype resources with vendor label
    """
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )


def wait_for_common_instancetypes_state(admin_client, should_exist, timeout=TIMEOUT_5MIN):
    """
    Wait for common-instancetypes to reach expected state (present or absent).

    Args:
        admin_client: DynamicClient instance
        should_exist (bool): True if instancetypes should be present, False if absent
        timeout: Timeout in seconds

    Raises:
        TimeoutExpiredError: If instancetypes don't reach expected state within timeout
    """
    LOGGER.info(f"Waiting for common-instancetypes to {'exist' if should_exist else 'be removed'}")
    try:
        for sample in TimeoutSampler(
            wait_timeout=timeout,
            sleep=10,
            func=get_common_instancetypes,
            admin_client=admin_client,
        ):
            instancetypes_exist = len(sample) > 0
            if instancetypes_exist == should_exist:
                LOGGER.info(
                    f"Common-instancetypes state verified: "
                    f"{'present' if should_exist else 'absent'} (count: {len(sample)})"
                )
                return
    except TimeoutExpiredError:
        LOGGER.error(
            f"Timeout waiting for common-instancetypes to {'exist' if should_exist else 'be removed'}. "
            f"Current count: {len(get_common_instancetypes(admin_client=admin_client))}"
        )
        raise


@pytest.mark.polarion("CNV-61256-1")
def test_disable_common_instancetypes(
    admin_client,
    hco_namespace,
    hyperconverged_resource_scope_function,
):
    """
    Test disabling common-instancetypes via HCO CR.

    Verifies that setting commonInstancetypesDeployment to Disabled removes
    all common-instancetype resources.
    """
    # Verify common-instancetypes exist initially
    initial_instancetypes = get_common_instancetypes(admin_client=admin_client)
    assert initial_instancetypes, "Common-instancetypes should exist before disabling"
    LOGGER.info(f"Found {len(initial_instancetypes)} common-instancetypes initially")

    # Disable common-instancetypes
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {"commonInstancetypesDeployment": "Disabled"}
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
    ):
        # Wait for instancetypes to be removed
        wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=False)

        # Verify all common-instancetypes are removed
        remaining_instancetypes = get_common_instancetypes(admin_client=admin_client)
        assert not remaining_instancetypes, (
            f"All common-instancetypes should be removed when disabled, "
            f"but found {len(remaining_instancetypes)}: {[it.name for it in remaining_instancetypes]}"
        )

    # After context exit (restore), verify instancetypes are back
    wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=True)
    restored_instancetypes = get_common_instancetypes(admin_client=admin_client)
    assert restored_instancetypes, "Common-instancetypes should be restored after re-enabling"


@pytest.mark.polarion("CNV-61256-2")
def test_enable_common_instancetypes(
    admin_client,
    hco_namespace,
    hyperconverged_resource_scope_function,
):
    """
    Test enabling common-instancetypes via HCO CR.

    Verifies that setting commonInstancetypesDeployment to Enabled deploys
    common-instancetype resources.
    """
    # First disable common-instancetypes
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {"commonInstancetypesDeployment": "Disabled"}
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
    ):
        # Wait for instancetypes to be removed
        wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=False)

        # Verify common-instancetypes are removed
        disabled_instancetypes = get_common_instancetypes(admin_client=admin_client)
        assert not disabled_instancetypes, "Common-instancetypes should not exist when disabled"

        # Now enable common-instancetypes explicitly
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Enabled"}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Wait for instancetypes to be deployed
            wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=True)

            # Verify common-instancetypes are deployed
            enabled_instancetypes = get_common_instancetypes(admin_client=admin_client)
            assert enabled_instancetypes, "Common-instancetypes should be deployed when enabled"
            LOGGER.info(f"Found {len(enabled_instancetypes)} common-instancetypes after enabling")


@pytest.mark.polarion("CNV-61256-3")
def test_common_instancetypes_default_behavior(admin_client):
    """
    Test default behavior for common-instancetypes.

    Verifies that by default (without explicitly setting commonInstancetypesDeployment),
    common-instancetypes are deployed.
    """
    instancetypes = get_common_instancetypes(admin_client=admin_client)
    assert instancetypes, (
        "Common-instancetypes should be deployed by default. "
        f"Expected at least one instancetype, but found {len(instancetypes)}"
    )
    LOGGER.info(f"Default behavior verified: found {len(instancetypes)} common-instancetypes")


@pytest.mark.polarion("CNV-61256-4")
def test_common_instancetypes_setting_persistence(
    admin_client,
    hco_namespace,
    hyperconverged_resource_scope_function,
):
    """
    Test that commonInstancetypesDeployment setting persists across HCO reconciliation.

    Verifies that the disabled state remains after HCO reconciles other changes.
    """
    # Disable common-instancetypes
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {"commonInstancetypesDeployment": "Disabled"}
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
    ):
        # Wait for instancetypes to be removed
        wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=False)

        # Trigger HCO reconciliation by updating another field
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "metadata": {"labels": {"test-persistence": "true"}}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Verify common-instancetypes remain disabled after reconciliation
            instancetypes_after_reconcile = get_common_instancetypes(admin_client=admin_client)
            assert not instancetypes_after_reconcile, (
                "Common-instancetypes should remain disabled after HCO reconciliation, "
                f"but found {len(instancetypes_after_reconcile)}"
            )
            LOGGER.info("Setting persistence verified: common-instancetypes remain disabled after reconciliation")
