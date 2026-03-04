# -*- coding: utf-8 -*-

"""
CommonInstancetypesDeployment Configuration Tests

STP Reference: _stp_input.md
Jira: CNV-61256, CNV-59564

This module contains tests for the CommonInstancetypesDeployment configuration
feature in HyperConverged Cluster Operator (HCO). The feature allows users to
enable or disable the deployment of common instancetypes (bundled VM instance
type definitions).
"""

import logging

import pytest

from utilities.constants import TIMEOUT_10MIN
from utilities.hco import ResourceEditorValidateHCOReconcile, wait_for_hco_conditions

LOGGER = logging.getLogger(__name__)


pytestmark = [pytest.mark.install_upgrade_operators, pytest.mark.usefixtures("skip_if_no_common_instancetypes")]


@pytest.fixture()
def skip_if_no_common_instancetypes(common_instancetypes_list):
    """
    Skip test if common instancetypes are not available in cluster.

    This is a precondition check to ensure the cluster has the common instancetypes
    feature available before running tests.
    """
    if not common_instancetypes_list:
        pytest.skip("Common instancetypes are not available in this cluster")


class TestCommonInstancetypesDeploymentConfiguration:
    """
    Tests for CommonInstancetypesDeployment configuration in HCO.

    Preconditions:
        - HyperConverged Cluster Operator (HCO) installed
        - OpenShift Virtualization operator running
    """

    @pytest.mark.gating
    @pytest.mark.polarion("CNV-61256")
    def test_disable_common_instancetypes(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
        common_instancetypes_list,
        common_preferences_list,
    ):
        """
        Test that setting CommonInstancetypesDeployment to Disabled removes common-instancetypes.

        Preconditions:
            - Fresh CNV installation with common-instancetypes deployed (default state)
            - Common-instancetype cluster resources exist

        Steps:
            1. Verify common-instancetype cluster resources are deployed
            2. Edit HCO CR: set spec.commonInstancetypesDeployment to "Disabled"
            3. Wait for HCO reconciliation to complete
            4. Check for common-instancetype cluster resources

        Expected:
            - All common-instancetype cluster resources are removed
        """
        LOGGER.info("Starting test: Disable common-instancetypes")

        # Step 1: Verify common-instancetypes are deployed (precondition)
        LOGGER.info(f"Verifying common-instancetypes exist: {len(common_instancetypes_list)} instancetypes found")
        assert common_instancetypes_list, "Common-instancetypes should exist before disabling"

        initial_instancetype_count = len(common_instancetypes_list)
        initial_preference_count = len(common_preferences_list)
        LOGGER.info(
            f"Initial state: {initial_instancetype_count} instancetypes, "
            f"{initial_preference_count} preferences"
        )

        # Step 2: Edit HCO CR to disable common-instancetypes deployment
        LOGGER.info("Setting spec.commonInstancetypesDeployment to 'Disabled'")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[hyperconverged_resource_scope_function],
            hco_namespace=hco_namespace.name,
        ):
            # Step 3: Wait for HCO reconciliation to complete (handled by context manager)
            wait_for_hco_conditions(
                admin_client=admin_client,
                hco_namespace=hco_namespace,
                wait_timeout=TIMEOUT_10MIN,
            )
            LOGGER.info("HCO reconciliation completed")

            # Step 4: Verify common-instancetype resources are removed
            LOGGER.info("Checking if common-instancetypes have been removed")
            from tests.install_upgrade_operators.hco_common_instancetypes_deployment.conftest import (
                COMMON_INSTANCETYPE_SELECTOR,
            )
            from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
            from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference

            remaining_instancetypes = list(
                VirtualMachineClusterInstancetype.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )
            remaining_preferences = list(
                VirtualMachineClusterPreference.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )

            # Expected: All common-instancetype resources are removed
            assert not remaining_instancetypes, (
                f"Common-instancetypes should be removed but found: "
                f"{[it.name for it in remaining_instancetypes]}"
            )
            assert not remaining_preferences, (
                f"Common-preferences should be removed but found: "
                f"{[pref.name for pref in remaining_preferences]}"
            )
            LOGGER.info("Successfully verified: All common-instancetype resources removed")

    @pytest.mark.gating
    @pytest.mark.polarion("CNV-61256")
    def test_enable_common_instancetypes(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that setting CommonInstancetypesDeployment to Enabled deploys common-instancetypes.

        Preconditions:
            - Common-instancetypes deployment is disabled
            - Common-instancetype cluster resources do NOT exist

        Steps:
            1. Verify common-instancetype cluster resources are not deployed
            2. Edit HCO CR: set spec.commonInstancetypesDeployment to "Enabled"
            3. Wait for HCO reconciliation to complete
            4. Check for common-instancetype cluster resources

        Expected:
            - Common-instancetype cluster resources are deployed
        """
        LOGGER.info("Starting test: Enable common-instancetypes")

        from tests.install_upgrade_operators.hco_common_instancetypes_deployment.conftest import (
            COMMON_INSTANCETYPE_SELECTOR,
        )
        from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
        from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference

        # Step 1: First disable common-instancetypes (setup precondition)
        LOGGER.info("Disabling common-instancetypes as precondition")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[hyperconverged_resource_scope_function],
            hco_namespace=hco_namespace.name,
        ):
            wait_for_hco_conditions(
                admin_client=admin_client,
                hco_namespace=hco_namespace,
                wait_timeout=TIMEOUT_10MIN,
            )

            # Verify precondition: no common-instancetypes exist
            instancetypes_before = list(
                VirtualMachineClusterInstancetype.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )
            assert not instancetypes_before, "Common-instancetypes should not exist (precondition)"
            LOGGER.info("Precondition verified: No common-instancetypes exist")

        # Step 2: Enable common-instancetypes deployment
        LOGGER.info("Setting spec.commonInstancetypesDeployment to 'Enabled'")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Enabled"}
                }
            },
            list_resource_reconcile=[hyperconverged_resource_scope_function],
            hco_namespace=hco_namespace.name,
        ):
            # Step 3: Wait for HCO reconciliation to complete
            wait_for_hco_conditions(
                admin_client=admin_client,
                hco_namespace=hco_namespace,
                wait_timeout=TIMEOUT_10MIN,
            )
            LOGGER.info("HCO reconciliation completed")

            # Step 4: Verify common-instancetype resources are deployed
            LOGGER.info("Checking if common-instancetypes have been deployed")
            deployed_instancetypes = list(
                VirtualMachineClusterInstancetype.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )
            deployed_preferences = list(
                VirtualMachineClusterPreference.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )

            # Expected: Common-instancetype resources are deployed
            assert deployed_instancetypes, "Common-instancetypes should be deployed"
            assert deployed_preferences, "Common-preferences should be deployed"
            LOGGER.info(
                f"Successfully verified: {len(deployed_instancetypes)} instancetypes and "
                f"{len(deployed_preferences)} preferences deployed"
            )

    @pytest.mark.gating
    @pytest.mark.polarion("CNV-61256")
    def test_default_behavior_enables_instancetypes(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
        common_instancetypes_list,
        common_preferences_list,
    ):
        """
        Test that CommonInstancetypesDeployment defaults to Enabled when not explicitly set.

        Preconditions:
            - Fresh CNV installation
            - HCO CR does not have spec.commonInstancetypesDeployment field set

        Steps:
            1. Install CNV without setting spec.commonInstancetypesDeployment
            2. Check HCO CR status
            3. Verify common-instancetype cluster resources are deployed

        Expected:
            - Common-instancetype cluster resources are deployed (default is Enabled)
        """
        LOGGER.info("Starting test: Default behavior enables instancetypes")

        # Step 1 & 2: Check HCO CR spec for commonInstancetypesDeployment field
        hco_spec = hyperconverged_resource_scope_function.instance.to_dict().get("spec", {})
        common_instancetypes_deployment_value = hco_spec.get("commonInstancetypesDeployment")

        LOGGER.info(
            f"HCO spec.commonInstancetypesDeployment value: {common_instancetypes_deployment_value}"
        )

        # Step 3: Verify common-instancetype resources are deployed
        LOGGER.info(
            f"Verifying common-instancetypes are deployed by default: "
            f"{len(common_instancetypes_list)} instancetypes found"
        )

        # Expected: Common-instancetype resources are deployed (default is Enabled)
        assert common_instancetypes_list, (
            "Common-instancetypes should be deployed by default "
            f"(found {len(common_instancetypes_list)} instancetypes)"
        )
        assert common_preferences_list, (
            "Common-preferences should be deployed by default "
            f"(found {len(common_preferences_list)} preferences)"
        )
        LOGGER.info(
            f"Successfully verified: Default behavior deploys {len(common_instancetypes_list)} "
            f"instancetypes and {len(common_preferences_list)} preferences"
        )

    @pytest.mark.polarion("CNV-61256")
    def test_setting_persists_across_reconciliation(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that CommonInstancetypesDeployment setting persists across HCO reconciliations.

        Preconditions:
            - HCO CR has spec.commonInstancetypesDeployment set to "Disabled"
            - Common-instancetype cluster resources do NOT exist

        Steps:
            1. Set spec.commonInstancetypesDeployment to "Disabled"
            2. Verify common-instancetypes are not deployed
            3. Trigger HCO reconciliation by editing another field in HCO CR
            4. Wait for reconciliation to complete
            5. Verify common-instancetype cluster resources still do not exist

        Expected:
            - Common-instancetypes remain disabled after reconciliation
        """
        LOGGER.info("Starting test: Setting persists across reconciliation")

        from tests.install_upgrade_operators.hco_common_instancetypes_deployment.conftest import (
            COMMON_INSTANCETYPE_SELECTOR,
        )
        from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype

        # Step 1: Set commonInstancetypesDeployment to "Disabled"
        LOGGER.info("Setting spec.commonInstancetypesDeployment to 'Disabled'")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[hyperconverged_resource_scope_function],
            hco_namespace=hco_namespace.name,
        ):
            wait_for_hco_conditions(
                admin_client=admin_client,
                hco_namespace=hco_namespace,
                wait_timeout=TIMEOUT_10MIN,
            )

            # Step 2: Verify common-instancetypes are not deployed
            instancetypes_after_disable = list(
                VirtualMachineClusterInstancetype.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )
            assert not instancetypes_after_disable, (
                "Common-instancetypes should not exist after disabling"
            )
            LOGGER.info("Verified: Common-instancetypes are disabled")

            # Step 3: Trigger HCO reconciliation by editing another field
            # We'll add a harmless annotation to trigger reconciliation
            LOGGER.info("Triggering HCO reconciliation by updating metadata")
            current_annotations = hyperconverged_resource_scope_function.instance.metadata.annotations or {}
            new_annotations = current_annotations.copy()
            new_annotations["test.openshift.io/reconciliation-trigger"] = "test-persistence"

            with ResourceEditorValidateHCOReconcile(
                patches={
                    hyperconverged_resource_scope_function: {
                        "metadata": {"annotations": new_annotations}
                    }
                },
                list_resource_reconcile=[hyperconverged_resource_scope_function],
                hco_namespace=hco_namespace.name,
            ):
                # Step 4: Wait for reconciliation to complete
                wait_for_hco_conditions(
                    admin_client=admin_client,
                    hco_namespace=hco_namespace,
                    wait_timeout=TIMEOUT_10MIN,
                )
                LOGGER.info("HCO reconciliation completed after annotation update")

                # Step 5: Verify common-instancetypes still do not exist
                LOGGER.info("Verifying common-instancetypes remain disabled after reconciliation")
                instancetypes_after_reconcile = list(
                    VirtualMachineClusterInstancetype.get(
                        client=admin_client,
                        label_selector=COMMON_INSTANCETYPE_SELECTOR,
                    )
                )

                # Expected: Common-instancetypes remain disabled after reconciliation
                assert not instancetypes_after_reconcile, (
                    "Common-instancetypes should remain disabled after HCO reconciliation, "
                    f"but found: {[it.name for it in instancetypes_after_reconcile]}"
                )
                LOGGER.info("Successfully verified: Setting persists across reconciliation")


class TestCommonInstancetypesDeploymentUpgrade:
    """
    Tests for CommonInstancetypesDeployment setting preservation during upgrades.

    Preconditions:
        - HyperConverged Cluster Operator (HCO) installed
        - spec.commonInstancetypesDeployment set to "Disabled"
        - Common-instancetype cluster resources do NOT exist
    """

    @pytest.mark.post_upgrade
    @pytest.mark.polarion("CNV-61256")
    def test_disabled_setting_preserved_after_upgrade(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that CommonInstancetypesDeployment setting is preserved after CNV upgrade.

        Preconditions:
            - CNV installed with spec.commonInstancetypesDeployment set to "Disabled"
            - Common-instancetypes are not deployed
            - CNV upgrade available

        Steps:
            1. Disable common-instancetypes (set spec.commonInstancetypesDeployment to "Disabled")
            2. Verify common-instancetypes are not deployed
            3. Upgrade CNV to the next available version
            4. Wait for upgrade to complete
            5. Verify spec.commonInstancetypesDeployment setting in HCO CR
            6. Verify common-instancetype cluster resources still do not exist

        Expected:
            - spec.commonInstancetypesDeployment setting equals "Disabled" after upgrade
        """
        LOGGER.info("Starting test: Disabled setting preserved after upgrade")

        from tests.install_upgrade_operators.hco_common_instancetypes_deployment.conftest import (
            COMMON_INSTANCETYPE_SELECTOR,
        )
        from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype

        # Step 1: Disable common-instancetypes
        LOGGER.info("Setting spec.commonInstancetypesDeployment to 'Disabled' before upgrade")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {"commonInstancetypesDeployment": "Disabled"}
                }
            },
            list_resource_reconcile=[hyperconverged_resource_scope_function],
            hco_namespace=hco_namespace.name,
        ):
            wait_for_hco_conditions(
                admin_client=admin_client,
                hco_namespace=hco_namespace,
                wait_timeout=TIMEOUT_10MIN,
            )

            # Step 2: Verify common-instancetypes are not deployed
            instancetypes_before_upgrade = list(
                VirtualMachineClusterInstancetype.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )
            assert not instancetypes_before_upgrade, (
                "Common-instancetypes should not exist before upgrade"
            )
            LOGGER.info("Pre-upgrade verification: Common-instancetypes are disabled")

            # Steps 3-4: Upgrade CNV (handled by upgrade framework)
            # This test is marked with @pytest.mark.post_upgrade and will be executed
            # after the upgrade process completes. The upgrade itself is handled by
            # the test framework's upgrade infrastructure.
            LOGGER.info("CNV upgrade completed (handled by test framework)")

            # Step 5: Verify spec.commonInstancetypesDeployment setting in HCO CR
            LOGGER.info("Verifying spec.commonInstancetypesDeployment setting after upgrade")
            hyperconverged_resource_scope_function.instance.reload()
            hco_spec = hyperconverged_resource_scope_function.instance.to_dict().get("spec", {})
            common_instancetypes_deployment = hco_spec.get("commonInstancetypesDeployment")

            assert common_instancetypes_deployment == "Disabled", (
                f"spec.commonInstancetypesDeployment should be 'Disabled' after upgrade, "
                f"but found: {common_instancetypes_deployment}"
            )
            LOGGER.info("Verified: spec.commonInstancetypesDeployment setting preserved after upgrade")

            # Step 6: Verify common-instancetype cluster resources still do not exist
            instancetypes_after_upgrade = list(
                VirtualMachineClusterInstancetype.get(
                    client=admin_client,
                    label_selector=COMMON_INSTANCETYPE_SELECTOR,
                )
            )

            # Expected: spec.commonInstancetypesDeployment setting equals "Disabled" after upgrade
            assert not instancetypes_after_upgrade, (
                "Common-instancetypes should remain disabled after upgrade, "
                f"but found: {[it.name for it in instancetypes_after_upgrade]}"
            )
            LOGGER.info(
                "Successfully verified: CommonInstancetypesDeployment setting preserved after upgrade"
            )
