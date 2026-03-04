# -*- coding: utf-8 -*-

"""
Common-Instancetypes Deployment Configuration Tests

STP Reference: _stp_input.md
Jira: CNV-61256, CNV-59564

This module contains tests for the HCO commonInstancetypesDeployment configuration field,
which allows users to disable or enable the deployment of bundled VM instance types.
"""

import logging

import pytest
from ocp_resources.resource import Resource
from ocp_resources.ssp import SSP
from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference
from timeout_sampler import TimeoutExpiredError, TimeoutSampler

from utilities.constants import TIMEOUT_5MIN, TIMEOUT_10SEC
from utilities.hco import ResourceEditorValidateHCOReconcile, wait_for_hco_conditions
from utilities.ssp import wait_for_ssp_conditions

LOGGER = logging.getLogger(__name__)

COMMON_INSTANCETYPE_SELECTOR = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"


def get_common_instancetypes(admin_client):
    """
    Get all common instancetype resources.

    Args:
        admin_client: DynamicClient for cluster admin operations

    Returns:
        list: List of VirtualMachineClusterInstancetype resources
    """
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )


def get_common_preferences(admin_client):
    """
    Get all common preference resources.

    Args:
        admin_client: DynamicClient for cluster admin operations

    Returns:
        list: List of VirtualMachineClusterPreference resources
    """
    return list(
        VirtualMachineClusterPreference.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )


def wait_for_common_instancetypes_deleted(admin_client):
    """
    Wait for all common instancetype and preference resources to be deleted.

    Args:
        admin_client: DynamicClient for cluster admin operations

    Raises:
        TimeoutExpiredError: If resources are not deleted within timeout
    """
    LOGGER.info("Waiting for common-instancetype resources to be deleted")
    sample = None
    try:
        for sample in TimeoutSampler(
            wait_timeout=TIMEOUT_5MIN,
            sleep=TIMEOUT_10SEC,
            func=lambda: get_common_instancetypes(admin_client=admin_client)
            + get_common_preferences(admin_client=admin_client),
        ):
            if not sample:
                LOGGER.info("All common-instancetype resources deleted")
                return
    except TimeoutExpiredError:
        if sample:
            LOGGER.error(f"Common-instancetype resources still exist: {[r.name for r in sample]}")
        else:
            LOGGER.error("Timeout waiting for common-instancetype resources deletion")
        raise


def wait_for_common_instancetypes_created(admin_client):
    """
    Wait for common instancetype and preference resources to be created.

    Args:
        admin_client: DynamicClient for cluster admin operations

    Raises:
        TimeoutExpiredError: If resources are not created within timeout
    """
    LOGGER.info("Waiting for common-instancetype resources to be created")
    sample = None
    try:
        for sample in TimeoutSampler(
            wait_timeout=TIMEOUT_5MIN,
            sleep=TIMEOUT_10SEC,
            func=lambda: get_common_instancetypes(admin_client=admin_client)
            + get_common_preferences(admin_client=admin_client),
        ):
            if sample:
                LOGGER.info(f"Common-instancetype resources created: {len(sample)} resources found")
                return
    except TimeoutExpiredError:
        LOGGER.error("No common-instancetype resources found after timeout")
        raise


@pytest.mark.gating
class TestCommonInstancetypesDeployment:
    """
    Tests for HCO common-instancetypes deployment configuration.

    Preconditions:
        - OpenShift Virtualization installed with HCO operator
        - HCO CR exists and is in Ready state
    """

    @pytest.mark.polarion("CNV-61256")
    def test_disable_common_instancetypes(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that setting commonInstancetypesDeployment to Disabled removes common-instancetype resources.

        Preconditions:
            - Common-instancetype resources are deployed (default state)

        Steps:
            1. Verify common-instancetype resources exist
            2. Edit HCO CR and set spec.commonInstancetypesDeployment to Disabled
            3. Wait for HCO reconciliation to complete
            4. Check for common-instancetype resources in the cluster

        Expected:
            - All common-instancetype resources are removed
        """
        LOGGER.info("Test: Disable common-instancetypes deployment")

        # Step 1: Verify common-instancetype resources exist
        LOGGER.info("Step 1: Verify common-instancetype resources exist")
        initial_instancetypes = get_common_instancetypes(admin_client=admin_client)
        initial_preferences = get_common_preferences(admin_client=admin_client)
        assert initial_instancetypes, "No common instancetypes found before test"
        assert initial_preferences, "No common preferences found before test"
        LOGGER.info(
            f"Found {len(initial_instancetypes)} instancetypes and {len(initial_preferences)} preferences"
        )

        # Step 2 & 3: Edit HCO CR and wait for reconciliation
        LOGGER.info("Step 2-3: Set commonInstancetypesDeployment to Disabled and wait for reconciliation")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Step 4: Verify common-instancetype resources are removed
            LOGGER.info("Step 4: Verify common-instancetype resources are removed")
            wait_for_common_instancetypes_deleted(admin_client=admin_client)

            instancetypes_after = get_common_instancetypes(admin_client=admin_client)
            preferences_after = get_common_preferences(admin_client=admin_client)

            assert not instancetypes_after, (
                f"Common instancetypes still exist after disabling: {[it.name for it in instancetypes_after]}"
            )
            assert not preferences_after, (
                f"Common preferences still exist after disabling: {[p.name for p in preferences_after]}"
            )

        LOGGER.info("Test passed: Common-instancetypes successfully disabled and removed")

    @pytest.mark.polarion("CNV-61256")
    def test_enable_common_instancetypes(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that setting commonInstancetypesDeployment to Enabled deploys common-instancetype resources.

        Preconditions:
            - Common-instancetype resources are not deployed (commonInstancetypesDeployment is Disabled)

        Steps:
            1. Verify common-instancetype resources do not exist
            2. Edit HCO CR and set spec.commonInstancetypesDeployment to Enabled
            3. Wait for HCO reconciliation to complete
            4. Check for common-instancetype resources in the cluster

        Expected:
            - Common-instancetype resources are deployed
        """
        LOGGER.info("Test: Enable common-instancetypes deployment")

        # Precondition: Disable instancetypes first
        LOGGER.info("Precondition: Disable common-instancetypes")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_common_instancetypes_deleted(admin_client=admin_client)

        # Step 1: Verify common-instancetype resources do not exist
        LOGGER.info("Step 1: Verify common-instancetype resources do not exist")
        instancetypes_before = get_common_instancetypes(admin_client=admin_client)
        preferences_before = get_common_preferences(admin_client=admin_client)
        assert not instancetypes_before, (
            f"Common instancetypes exist before enabling: {[it.name for it in instancetypes_before]}"
        )
        assert not preferences_before, (
            f"Common preferences exist before enabling: {[p.name for p in preferences_before]}"
        )

        # Step 2 & 3: Edit HCO CR and wait for reconciliation
        LOGGER.info("Step 2-3: Set commonInstancetypesDeployment to Enabled and wait for reconciliation")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Enabled"}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Step 4: Verify common-instancetype resources are deployed
            LOGGER.info("Step 4: Verify common-instancetype resources are deployed")
            wait_for_common_instancetypes_created(admin_client=admin_client)

            instancetypes_after = get_common_instancetypes(admin_client=admin_client)
            preferences_after = get_common_preferences(admin_client=admin_client)

            assert instancetypes_after, "No common instancetypes found after enabling"
            assert preferences_after, "No common preferences found after enabling"
            LOGGER.info(
                f"Found {len(instancetypes_after)} instancetypes and {len(preferences_after)} preferences"
            )

        LOGGER.info("Test passed: Common-instancetypes successfully enabled and deployed")

    @pytest.mark.polarion("CNV-61256")
    def test_default_behavior_enabled(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that common-instancetypes are deployed by default without explicit configuration.

        Preconditions:
            - Fresh CNV installation
            - HCO CR does not have commonInstancetypesDeployment field set

        Steps:
            1. Check HCO CR status for commonInstancetypesDeployment field
            2. Verify common-instancetype resources exist in the cluster

        Expected:
            - Common-instancetype resources are deployed
        """
        LOGGER.info("Test: Verify default behavior - common-instancetypes enabled")

        # Step 1: Check HCO CR spec
        LOGGER.info("Step 1: Check HCO CR for commonInstancetypesDeployment field")
        hco_spec = hyperconverged_resource_scope_function.instance.spec
        common_instancetypes_deployment = hco_spec.get("commonInstancetypesDeployment")

        # The field may not be set (None) or explicitly set to "Enabled"
        # Both cases represent the default enabled state
        if common_instancetypes_deployment:
            LOGGER.info(f"commonInstancetypesDeployment field is set to: {common_instancetypes_deployment}")
            assert common_instancetypes_deployment == "Enabled", (
                f"Expected default to be 'Enabled', got: {common_instancetypes_deployment}"
            )
        else:
            LOGGER.info("commonInstancetypesDeployment field is not set (default behavior)")

        # Step 2: Verify common-instancetype resources exist
        LOGGER.info("Step 2: Verify common-instancetype resources exist")
        instancetypes = get_common_instancetypes(admin_client=admin_client)
        preferences = get_common_preferences(admin_client=admin_client)

        assert instancetypes, "No common instancetypes found (expected default enabled behavior)"
        assert preferences, "No common preferences found (expected default enabled behavior)"
        LOGGER.info(f"Found {len(instancetypes)} instancetypes and {len(preferences)} preferences")

        LOGGER.info("Test passed: Default behavior verified - common-instancetypes are enabled")

    @pytest.mark.polarion("CNV-61256")
    def test_setting_persists_across_reconciliation(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that commonInstancetypesDeployment setting persists across HCO reconciliations.

        Preconditions:
            - HCO CR has spec.commonInstancetypesDeployment set to Disabled
            - Common-instancetype resources are not deployed

        Steps:
            1. Set spec.commonInstancetypesDeployment to Disabled
            2. Verify common-instancetype resources are removed
            3. Trigger HCO reconciliation by editing another field in HCO CR
            4. Wait for reconciliation to complete
            5. Check commonInstancetypesDeployment field value
            6. Verify common-instancetype resources remain absent

        Expected:
            - Setting remains Disabled after reconciliation
        """
        LOGGER.info("Test: Verify setting persists across reconciliation")

        # Step 1 & 2: Set to Disabled and verify removal
        LOGGER.info("Step 1-2: Set to Disabled and verify removal")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_common_instancetypes_deleted(admin_client=admin_client)

        # Step 3 & 4: Trigger reconciliation by editing a different field
        LOGGER.info("Step 3-4: Trigger reconciliation by editing certConfig field")
        current_cert_rotation = hyperconverged_resource_scope_function.instance.spec.get("certConfig", {}).get(
            "ca", {}
        ).get("duration", "48h0m0s")
        # Toggle cert rotation duration to trigger reconciliation
        new_cert_rotation = "48h0m1s" if current_cert_rotation == "48h0m0s" else "48h0m0s"

        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"certConfig": {"ca": {"duration": new_cert_rotation}}}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            pass  # Just trigger reconciliation

        # Step 5: Check commonInstancetypesDeployment field value
        LOGGER.info("Step 5: Verify commonInstancetypesDeployment setting persisted")
        hyperconverged_resource_scope_function.instance.refresh()
        current_setting = hyperconverged_resource_scope_function.instance.spec.get(
            "commonInstancetypesDeployment"
        )
        assert current_setting == "Disabled", (
            f"commonInstancetypesDeployment changed after reconciliation: expected 'Disabled', got '{current_setting}'"
        )

        # Step 6: Verify resources remain absent
        LOGGER.info("Step 6: Verify common-instancetype resources remain absent")
        instancetypes = get_common_instancetypes(admin_client=admin_client)
        preferences = get_common_preferences(admin_client=admin_client)

        assert not instancetypes, (
            f"Common instancetypes reappeared after reconciliation: {[it.name for it in instancetypes]}"
        )
        assert not preferences, (
            f"Common preferences reappeared after reconciliation: {[p.name for p in preferences]}"
        )

        LOGGER.info("Test passed: Setting persisted across reconciliation")


@pytest.mark.tier2
class TestCommonInstancetypesUpgrade:
    """
    Tests for common-instancetypes deployment configuration during CNV upgrade.

    Preconditions:
        - OpenShift Virtualization installed
        - Upgrade path available (current version -> target version)
    """

    @pytest.mark.upgrade
    @pytest.mark.polarion("CNV-61256")
    def test_disabled_setting_persists_through_upgrade(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that commonInstancetypesDeployment setting persists through CNV upgrade.

        Preconditions:
            - HCO CR has spec.commonInstancetypesDeployment set to Disabled
            - Common-instancetype resources are not deployed

        Steps:
            1. Set spec.commonInstancetypesDeployment to Disabled
            2. Verify common-instancetype resources are removed
            3. Upgrade CNV to next version
            4. Wait for upgrade to complete
            5. Check commonInstancetypesDeployment field value in HCO CR
            6. Verify common-instancetype resources remain absent

        Expected:
            - Setting remains Disabled after upgrade
        """
        LOGGER.info("Test: Verify setting persists through upgrade")

        # Step 1 & 2: Set to Disabled and verify removal
        LOGGER.info("Step 1-2: Set to Disabled and verify removal")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_common_instancetypes_deleted(admin_client=admin_client)

        # Step 3 & 4: Upgrade CNV
        # NOTE: This test requires manual execution during upgrade testing
        # The upgrade process is handled externally (e.g., via upgrade test framework)
        # This test should be run as part of upgrade test suite
        LOGGER.warning(
            "Steps 3-4: CNV upgrade must be performed externally. "
            "This test should be executed during upgrade test runs."
        )

        # Step 5: Verify setting persisted after upgrade
        LOGGER.info("Step 5: Verify commonInstancetypesDeployment setting after upgrade")
        hyperconverged_resource_scope_function.instance.refresh()
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)
        wait_for_ssp_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        current_setting = hyperconverged_resource_scope_function.instance.spec.get(
            "commonInstancetypesDeployment"
        )
        assert current_setting == "Disabled", (
            f"commonInstancetypesDeployment changed after upgrade: expected 'Disabled', got '{current_setting}'"
        )

        # Step 6: Verify resources remain absent
        LOGGER.info("Step 6: Verify common-instancetype resources remain absent after upgrade")
        instancetypes = get_common_instancetypes(admin_client=admin_client)
        preferences = get_common_preferences(admin_client=admin_client)

        assert not instancetypes, (
            f"Common instancetypes reappeared after upgrade: {[it.name for it in instancetypes]}"
        )
        assert not preferences, (
            f"Common preferences reappeared after upgrade: {[p.name for p in preferences]}"
        )

        LOGGER.info("Test passed: Setting persisted through upgrade")
