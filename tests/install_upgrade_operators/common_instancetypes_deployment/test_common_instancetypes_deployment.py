"""
Tests for HCO commonInstancetypesDeployment configuration

Feature: CNV-61256 - Unable to Disable Common-Instancetypes Deployment from HCO
Bug: CNV-59564
"""

import logging

import pytest
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)

from tests.install_upgrade_operators.common_instancetypes_deployment.conftest import (
    COMMON_INSTANCETYPE_SELECTOR,
    COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY,
    set_common_instancetypes_deployment_spec,
    wait_for_common_instancetypes_deleted,
    wait_for_common_instancetypes_deployed,
)
from utilities.hco import wait_for_hco_conditions

LOGGER = logging.getLogger(__name__)

pytestmark = [pytest.mark.tier1, pytest.mark.post_upgrade]


class TestCommonInstancetypesDeploymentDisable:
    """
    Test suite for disabling common-instancetypes deployment via HCO CR
    """

    @pytest.mark.polarion("CNV-61256-01")
    def test_disable_common_instancetypes_deployment(
        self,
        admin_client,
        unprivileged_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
        common_instancetypes_list,
    ):
        """
        Test Scenario 1: Disable Common-Instancetypes

        Steps:
            1. Verify common-instancetypes are deployed (default)
            2. Edit HCO CR: set commonInstancetypesDeployment: Disabled
            3. Wait for HCO reconciliation
            4. Check for common-instancetype resources

        Expected Result:
            All common-instancetype resources are removed

        Polarion:
            assignee: sgott
            casecomponent: HCO
            caseimportance: critical
            initialEstimate: 1/4h
            testSteps:
                1. Verify common-instancetypes deployed (default)
                2. Edit HCO CR: set commonInstancetypesDeployment: Disabled
                3. Wait for HCO reconciliation
                4. Check for common-instancetype resources
            expectedResults:
                1. Common-instancetypes are present
                2. HCO CR updated successfully
                3. HCO reconciliation completes
                4. All common-instancetype resources removed
        """
        LOGGER.info("Step 1: Verify common-instancetypes are deployed by default")
        assert common_instancetypes_list, "No common instancetypes found before disabling"
        initial_count = len(common_instancetypes_list)
        LOGGER.info(f"Found {initial_count} common instancetypes before disabling")

        LOGGER.info("Step 2: Edit HCO CR to disable common instancetypes deployment")
        set_common_instancetypes_deployment_spec(
            admin_client=admin_client,
            hco_namespace=hco_namespace,
            hyperconverged_resource=hyperconverged_resource_scope_function,
            value="Disabled",
        )

        LOGGER.info("Step 3: Wait for HCO reconciliation")
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        LOGGER.info("Step 4: Verify all common-instancetype resources are removed")
        wait_for_common_instancetypes_deleted(unprivileged_client=unprivileged_client)

        # Double-check that instancetypes are actually gone
        remaining_instancetypes = list(
            VirtualMachineClusterInstancetype.get(
                client=unprivileged_client,
                label_selector=COMMON_INSTANCETYPE_SELECTOR,
            )
        )
        assert not remaining_instancetypes, (
            f"Expected all common instancetypes to be deleted, but found: "
            f"{[it.name for it in remaining_instancetypes]}"
        )
        LOGGER.info("Successfully verified that all common instancetypes have been removed")

        # Restore to enabled state for cleanup
        LOGGER.info("Restoring common instancetypes deployment to enabled state")
        set_common_instancetypes_deployment_spec(
            admin_client=admin_client,
            hco_namespace=hco_namespace,
            hyperconverged_resource=hyperconverged_resource_scope_function,
            value="Enabled",
        )
        wait_for_common_instancetypes_deployed(unprivileged_client=unprivileged_client)


class TestCommonInstancetypesDeploymentEnable:
    """
    Test suite for enabling common-instancetypes deployment via HCO CR
    """

    @pytest.mark.polarion("CNV-61256-02")
    def test_enable_common_instancetypes_deployment(
        self,
        admin_client,
        unprivileged_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test Scenario 2: Enable Common-Instancetypes

        Steps:
            1. Disable common-instancetypes first
            2. Verify common-instancetypes not deployed
            3. Edit HCO CR: set commonInstancetypesDeployment: Enabled
            4. Wait for HCO reconciliation
            5. Check for common-instancetype resources

        Expected Result:
            Common-instancetype resources are deployed

        Polarion:
            assignee: sgott
            casecomponent: HCO
            caseimportance: critical
            initialEstimate: 1/4h
            testSteps:
                1. Disable common-instancetypes
                2. Verify common-instancetypes not deployed
                3. Edit HCO CR: set commonInstancetypesDeployment: Enabled
                4. Wait for HCO reconciliation
                5. Check for common-instancetype resources
            expectedResults:
                1. Common-instancetypes disabled successfully
                2. No common-instancetypes present
                3. HCO CR updated successfully
                4. HCO reconciliation completes
                5. Common-instancetype resources deployed
        """
        LOGGER.info("Step 1: Disable common-instancetypes first")
        set_common_instancetypes_deployment_spec(
            admin_client=admin_client,
            hco_namespace=hco_namespace,
            hyperconverged_resource=hyperconverged_resource_scope_function,
            value="Disabled",
        )
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        LOGGER.info("Step 2: Verify common-instancetypes are not deployed")
        wait_for_common_instancetypes_deleted(unprivileged_client=unprivileged_client)
        disabled_instancetypes = list(
            VirtualMachineClusterInstancetype.get(
                client=unprivileged_client,
                label_selector=COMMON_INSTANCETYPE_SELECTOR,
            )
        )
        assert not disabled_instancetypes, (
            f"Expected no common instancetypes when disabled, but found: "
            f"{[it.name for it in disabled_instancetypes]}"
        )

        LOGGER.info("Step 3: Edit HCO CR to enable common instancetypes deployment")
        set_common_instancetypes_deployment_spec(
            admin_client=admin_client,
            hco_namespace=hco_namespace,
            hyperconverged_resource=hyperconverged_resource_scope_function,
            value="Enabled",
        )

        LOGGER.info("Step 4: Wait for HCO reconciliation")
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        LOGGER.info("Step 5: Verify common-instancetype resources are deployed")
        wait_for_common_instancetypes_deployed(unprivileged_client=unprivileged_client)

        # Verify instancetypes and preferences are present
        enabled_instancetypes = list(
            VirtualMachineClusterInstancetype.get(
                client=unprivileged_client,
                label_selector=COMMON_INSTANCETYPE_SELECTOR,
            )
        )
        assert enabled_instancetypes, "Expected common instancetypes to be deployed after enabling"
        LOGGER.info(f"Successfully verified {len(enabled_instancetypes)} common instancetypes are deployed")

        enabled_preferences = list(
            VirtualMachineClusterPreference.get(
                client=unprivileged_client,
                label_selector=COMMON_INSTANCETYPE_SELECTOR,
            )
        )
        assert enabled_preferences, "Expected common preferences to be deployed after enabling"
        LOGGER.info(f"Successfully verified {len(enabled_preferences)} common preferences are deployed")


class TestCommonInstancetypesDeploymentDefault:
    """
    Test suite for default behavior of common-instancetypes deployment
    """

    @pytest.mark.polarion("CNV-61256-03")
    def test_default_common_instancetypes_deployment(
        self,
        unprivileged_client,
        hyperconverged_resource_scope_function,
        common_instancetypes_list,
        common_preferences_list,
    ):
        """
        Test Scenario 3: Default Behavior

        Steps:
            1. Check HCO CR for commonInstancetypesDeployment field
            2. Verify common-instancetypes are deployed by default

        Expected Result:
            Default behavior is enabled, instancetypes are deployed

        Polarion:
            assignee: sgott
            casecomponent: HCO
            caseimportance: critical
            initialEstimate: 1/4h
            testSteps:
                1. Check HCO status
                2. Verify common-instancetypes deployed
            expectedResults:
                1. Default is enabled or field not set
                2. Instancetypes deployed
        """
        LOGGER.info("Step 1: Check HCO CR for commonInstancetypesDeployment field")
        hco_spec = hyperconverged_resource_scope_function.instance.to_dict()["spec"]
        deployment_setting = hco_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY)

        # Default can be either "Enabled" or not set (which defaults to enabled)
        if deployment_setting:
            LOGGER.info(f"commonInstancetypesDeployment is set to: {deployment_setting}")
            assert deployment_setting == "Enabled", (
                f"Expected default to be Enabled, but found: {deployment_setting}"
            )
        else:
            LOGGER.info("commonInstancetypesDeployment is not set (defaults to enabled)")

        LOGGER.info("Step 2: Verify common-instancetypes are deployed by default")
        assert common_instancetypes_list, "No common instancetypes found with default configuration"
        assert common_preferences_list, "No common preferences found with default configuration"

        LOGGER.info(
            f"Successfully verified default behavior: {len(common_instancetypes_list)} instancetypes "
            f"and {len(common_preferences_list)} preferences are deployed"
        )


class TestCommonInstancetypesDeploymentPersistence:
    """
    Test suite for persistence of commonInstancetypesDeployment setting
    """

    @pytest.mark.polarion("CNV-61256-04")
    def test_setting_persistence_across_reconciliation(
        self,
        admin_client,
        unprivileged_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test Scenario 4: Setting Persistence

        Steps:
            1. Set commonInstancetypesDeployment: Disabled
            2. Verify instancetypes are removed
            3. Trigger HCO reconciliation by editing another field
            4. Verify commonInstancetypesDeployment remains Disabled
            5. Verify instancetypes remain disabled

        Expected Result:
            Setting persists across reconciliations

        Polarion:
            assignee: sgott
            casecomponent: HCO
            caseimportance: high
            initialEstimate: 1/4h
            testSteps:
                1. Set commonInstancetypesDeployment: Disabled
                2. Verify setting and instancetypes removed
                3. Trigger HCO reconciliation
                4. Verify setting persists
            expectedResults:
                1. Setting updated successfully
                2. Instancetypes removed
                3. Reconciliation completes
                4. Setting persists, instancetypes remain disabled
        """
        LOGGER.info("Step 1: Set commonInstancetypesDeployment to Disabled")
        set_common_instancetypes_deployment_spec(
            admin_client=admin_client,
            hco_namespace=hco_namespace,
            hyperconverged_resource=hyperconverged_resource_scope_function,
            value="Disabled",
        )
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        LOGGER.info("Step 2: Verify instancetypes are removed")
        wait_for_common_instancetypes_deleted(unprivileged_client=unprivileged_client)

        # Get current spec to verify the setting
        hco_spec_before = hyperconverged_resource_scope_function.instance.to_dict()["spec"]
        assert hco_spec_before.get(COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY) == "Disabled", (
            "Expected commonInstancetypesDeployment to be Disabled before reconciliation"
        )

        LOGGER.info("Step 3: Trigger HCO reconciliation by adding/updating an annotation")
        from ocp_resources.resource import ResourceEditor

        # Add a harmless annotation to trigger reconciliation
        annotation_editor = ResourceEditor(
            patches={
                hyperconverged_resource_scope_function: {
                    "metadata": {"annotations": {"test-persistence": "triggered-reconciliation"}}
                }
            }
        )
        annotation_editor.update(backup_resources=True)
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        LOGGER.info("Step 4: Verify commonInstancetypesDeployment setting persists")
        hyperconverged_resource_scope_function.reload()
        hco_spec_after = hyperconverged_resource_scope_function.instance.to_dict()["spec"]
        assert hco_spec_after.get(COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY) == "Disabled", (
            "Expected commonInstancetypesDeployment to remain Disabled after reconciliation"
        )

        LOGGER.info("Step 5: Verify instancetypes remain disabled")
        remaining_instancetypes = list(
            VirtualMachineClusterInstancetype.get(
                client=unprivileged_client,
                label_selector=COMMON_INSTANCETYPE_SELECTOR,
            )
        )
        assert not remaining_instancetypes, (
            f"Expected instancetypes to remain disabled after reconciliation, but found: "
            f"{[it.name for it in remaining_instancetypes]}"
        )
        LOGGER.info("Successfully verified that setting persists across reconciliation")

        # Cleanup: restore annotation and enable instancetypes
        annotation_editor.restore()
        set_common_instancetypes_deployment_spec(
            admin_client=admin_client,
            hco_namespace=hco_namespace,
            hyperconverged_resource=hyperconverged_resource_scope_function,
            value="Enabled",
        )
        wait_for_common_instancetypes_deployed(unprivileged_client=unprivileged_client)


@pytest.mark.tier2
@pytest.mark.upgrade
class TestCommonInstancetypesDeploymentUpgrade:
    """
    Test suite for upgrade scenarios with commonInstancetypesDeployment setting
    """

    @pytest.mark.polarion("CNV-61256-05")
    def test_upgrade_with_disabled_common_instancetypes(
        self,
        unprivileged_client,
        hyperconverged_resource_scope_function,
        disabled_common_instancetypes_deployment,
    ):
        """
        Test Scenario 5: Upgrade with Disabled Setting

        Note: This test verifies the setting is preserved in current state.
        Actual upgrade testing would be done in upgrade test suites.

        Steps:
            1. Verify common-instancetypes are disabled
            2. Verify setting is present in HCO CR
            3. Verify instancetypes remain disabled

        Expected Result:
            Setting is preserved and respected

        Polarion:
            assignee: sgott
            casecomponent: HCO
            caseimportance: high
            initialEstimate: 1/4h
            testSteps:
                1. Disable common-instancetypes
                2. Verify setting preserved
                3. Verify instancetypes still disabled
            expectedResults:
                1. Common-instancetypes disabled
                2. Setting present in HCO CR
                3. Instancetypes remain disabled
        """
        LOGGER.info("Step 1: Verify common-instancetypes are disabled")
        disabled_instancetypes = list(
            VirtualMachineClusterInstancetype.get(
                client=unprivileged_client,
                label_selector=COMMON_INSTANCETYPE_SELECTOR,
            )
        )
        assert not disabled_instancetypes, (
            f"Expected no common instancetypes when disabled, but found: "
            f"{[it.name for it in disabled_instancetypes]}"
        )

        LOGGER.info("Step 2: Verify setting is present in HCO CR")
        hco_spec = hyperconverged_resource_scope_function.instance.to_dict()["spec"]
        deployment_setting = hco_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT_SPEC_KEY)
        assert deployment_setting == "Disabled", (
            f"Expected commonInstancetypesDeployment to be Disabled, but found: {deployment_setting}"
        )

        LOGGER.info("Step 3: Verify instancetypes remain disabled")
        # This simulates the state that should be preserved through upgrade
        remaining_instancetypes = list(
            VirtualMachineClusterInstancetype.get(
                client=unprivileged_client,
                label_selector=COMMON_INSTANCETYPE_SELECTOR,
            )
        )
        assert not remaining_instancetypes, (
            "Expected instancetypes to remain disabled (simulating post-upgrade state)"
        )
        LOGGER.info("Successfully verified that disabled state is maintained")
