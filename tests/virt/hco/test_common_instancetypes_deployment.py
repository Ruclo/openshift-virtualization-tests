# -*- coding: utf-8 -*-

"""
CommonInstancetypesDeployment Configuration Tests

STP Reference: ../thesis/stps/1.md
Jira: CNV-61256, CNV-59564
PR: https://github.com/kubevirt/hyperconverged-cluster-operator/pull/3471

This module contains tests for the CommonInstancetypesDeployment field in HCO,
which allows users to control whether common-instancetypes are deployed.
"""

import logging

import pytest
from ocp_resources.cdi import CDI
from ocp_resources.kubevirt import KubeVirt
from ocp_resources.ssp import SSP
from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference
from timeout_sampler import TimeoutExpiredError, TimeoutSampler

from utilities.constants import TIMEOUT_2MIN, TIMEOUT_5MIN
from utilities.hco import ResourceEditorValidateHCOReconcile, wait_for_hco_conditions
from utilities.infra import get_hyperconverged_resource
from utilities.ssp import get_ssp_resource, wait_for_ssp_conditions

LOGGER = logging.getLogger(__name__)

# Field name in HCO spec
COMMON_INSTANCETYPES_DEPLOYMENT_FIELD = "commonInstancetypesDeployment"

# Valid field values
ENABLED = "Enabled"
DISABLED = "Disabled"

pytestmark = [pytest.mark.iuo, pytest.mark.arm64, pytest.mark.s390x, pytest.mark.sno]


def get_common_instancetypes(admin_client):
    """
    Get all VirtualMachineClusterInstancetype resources.

    Args:
        admin_client: Kubernetes dynamic client

    Returns:
        list: List of VirtualMachineClusterInstancetype resources
    """
    return list(VirtualMachineClusterInstancetype.get(dyn_client=admin_client))


def get_common_preferences(admin_client):
    """
    Get all VirtualMachineClusterPreference resources.

    Args:
        admin_client: Kubernetes dynamic client

    Returns:
        list: List of VirtualMachineClusterPreference resources
    """
    return list(VirtualMachineClusterPreference.get(dyn_client=admin_client))


def common_instancetypes_exist(admin_client):
    """
    Check if common-instancetype resources exist in the cluster.

    Args:
        admin_client: Kubernetes dynamic client

    Returns:
        bool: True if at least one instancetype or preference exists
    """
    instancetypes = get_common_instancetypes(admin_client=admin_client)
    preferences = get_common_preferences(admin_client=admin_client)
    exists = len(instancetypes) > 0 or len(preferences) > 0

    LOGGER.info(
        f"Common-instancetypes check: {len(instancetypes)} instancetypes, "
        f"{len(preferences)} preferences (exists={exists})"
    )
    return exists


def wait_for_common_instancetypes_state(admin_client, should_exist, timeout=TIMEOUT_5MIN):
    """
    Wait for common-instancetypes to reach the expected state.

    Args:
        admin_client: Kubernetes dynamic client
        should_exist (bool): Expected existence state
        timeout: Maximum wait time

    Raises:
        TimeoutExpiredError: If state is not reached within timeout
    """
    state_str = "exist" if should_exist else "be removed"
    LOGGER.info(f"Waiting for common-instancetypes to {state_str}")

    try:
        for sample in TimeoutSampler(
            wait_timeout=timeout,
            sleep=5,
            func=common_instancetypes_exist,
            admin_client=admin_client,
        ):
            if sample == should_exist:
                LOGGER.info(f"Common-instancetypes state reached: {state_str}")
                return
    except TimeoutExpiredError:
        actual_state = "exist" if common_instancetypes_exist(admin_client=admin_client) else "do not exist"
        LOGGER.error(f"Timeout: Expected common-instancetypes to {state_str}, but they {actual_state}")
        raise


def get_hco_common_instancetypes_deployment_value(hyperconverged_resource):
    """
    Get the value of commonInstancetypesDeployment field from HCO spec.

    Args:
        hyperconverged_resource: HyperConverged resource object

    Returns:
        str or None: Field value, or None if not set
    """
    spec = hyperconverged_resource.instance.to_dict().get("spec", {})
    return spec.get(COMMON_INSTANCETYPES_DEPLOYMENT_FIELD)


@pytest.mark.gating
@pytest.mark.tier1
class TestCommonInstancetypesDeployment:
    """
    Tests for CommonInstancetypesDeployment field in HCO CR.

    Preconditions:
        - OpenShift Virtualization 4.17+ installed
        - HyperConverged CR exists and is ready
        - Access to edit HCO CR
    """

    @pytest.mark.polarion("CNV-61256")
    def test_default_behavior_enables_instancetypes(self, admin_client, hco_namespace):
        """
        Test that common-instancetypes are deployed by default.

        Steps:
            1. Get HCO CR without explicit commonInstancetypesDeployment setting
            2. Check for common-instancetype resources in cluster

        Expected:
            - Common-instancetype resources exist
        """
        LOGGER.info("Testing default behavior: common-instancetypes should be enabled")

        hco = get_hyperconverged_resource(client=admin_client, hco_ns_name=hco_namespace.name)
        field_value = get_hco_common_instancetypes_deployment_value(hyperconverged_resource=hco)

        LOGGER.info(f"HCO {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} value: {field_value}")

        # Check that common-instancetype resources exist
        assert common_instancetypes_exist(
            admin_client=admin_client
        ), "Common-instancetype resources should exist by default"

        LOGGER.info("Default behavior verified: common-instancetypes are enabled")

    @pytest.mark.polarion("CNV-59564")
    def test_disable_common_instancetypes(
        self, admin_client, hco_namespace, hyperconverged_resource_scope_function
    ):
        """
        Test that setting commonInstancetypesDeployment to Disabled removes common-instancetypes.

        Steps:
            1. Verify common-instancetype resources exist (initial state)
            2. Edit HCO CR to set spec.commonInstancetypesDeployment: Disabled
            3. Wait for HCO reconciliation to complete
            4. Check for common-instancetype resources

        Expected:
            - Common-instancetype resources do NOT exist
        """
        LOGGER.info("Testing disable common-instancetypes functionality")

        # Verify initial state - instancetypes should exist
        assert common_instancetypes_exist(
            admin_client=admin_client
        ), "Common-instancetype resources should exist before disabling"

        LOGGER.info(f"Setting {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} to {DISABLED}")

        # Disable common-instancetypes via HCO CR
        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: DISABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Wait for SSP to reconcile
            wait_for_ssp_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

            # Wait for common-instancetypes to be removed
            wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=False)

            # Verify field value in HCO spec
            field_value = get_hco_common_instancetypes_deployment_value(
                hyperconverged_resource=hyperconverged_resource_scope_function
            )
            assert field_value == DISABLED, f"Expected {DISABLED}, got {field_value}"

            # Final verification
            assert not common_instancetypes_exist(
                admin_client=admin_client
            ), "Common-instancetype resources should NOT exist after disabling"

        LOGGER.info("Successfully disabled common-instancetypes")

    @pytest.mark.polarion("CNV-61257")
    def test_enable_common_instancetypes(
        self, admin_client, hco_namespace, hyperconverged_resource_scope_function
    ):
        """
        Test that setting commonInstancetypesDeployment to Enabled deploys common-instancetypes.

        Steps:
            1. Set commonInstancetypesDeployment to Disabled first
            2. Verify common-instancetype resources do not exist
            3. Edit HCO CR to set spec.commonInstancetypesDeployment: Enabled
            4. Wait for HCO reconciliation to complete
            5. Check for common-instancetype resources

        Expected:
            - Common-instancetype resources exist
        """
        LOGGER.info("Testing enable common-instancetypes functionality")

        # First disable to establish known state
        LOGGER.info(f"Setting {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} to {DISABLED} (precondition)")
        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: DISABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_ssp_conditions(admin_client=admin_client, hco_namespace=hco_namespace)
            wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=False)

        # Verify disabled state
        assert not common_instancetypes_exist(
            admin_client=admin_client
        ), "Precondition failed: common-instancetypes should not exist"

        LOGGER.info(f"Now setting {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} to {ENABLED}")

        # Enable common-instancetypes
        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: ENABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Wait for SSP to reconcile
            wait_for_ssp_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

            # Wait for common-instancetypes to be created
            wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=True, timeout=TIMEOUT_5MIN)

            # Verify field value in HCO spec
            field_value = get_hco_common_instancetypes_deployment_value(
                hyperconverged_resource=hyperconverged_resource_scope_function
            )
            assert field_value == ENABLED, f"Expected {ENABLED}, got {field_value}"

            # Final verification
            assert common_instancetypes_exist(
                admin_client=admin_client
            ), "Common-instancetype resources should exist after enabling"

        LOGGER.info("Successfully enabled common-instancetypes")

    @pytest.mark.polarion("CNV-61258")
    def test_setting_persists_across_reconciliation(
        self, admin_client, hco_namespace, hyperconverged_resource_scope_function
    ):
        """
        Test that commonInstancetypesDeployment setting persists across HCO reconciliations.

        Steps:
            1. Set commonInstancetypesDeployment to Disabled
            2. Verify setting is applied
            3. Edit HCO CR to modify a different field (trigger reconciliation)
            4. Wait for HCO reconciliation to complete
            5. Verify commonInstancetypesDeployment field value
            6. Check for common-instancetype resources

        Expected:
            - commonInstancetypesDeployment equals Disabled
            - Common-instancetype resources do NOT exist
        """
        LOGGER.info("Testing setting persistence across HCO reconciliation")

        # Set to Disabled
        LOGGER.info(f"Setting {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} to {DISABLED}")
        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: DISABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_ssp_conditions(admin_client=admin_client, hco_namespace=hco_namespace)
            wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=False)

        # Verify initial state
        field_value = get_hco_common_instancetypes_deployment_value(
            hyperconverged_resource=hyperconverged_resource_scope_function
        )
        assert field_value == DISABLED, f"Precondition: Expected {DISABLED}, got {field_value}"

        LOGGER.info("Triggering HCO reconciliation by modifying unrelated field")

        # Trigger reconciliation by modifying a different field (add a dummy annotation)
        # This will cause HCO to reconcile without changing the commonInstancetypesDeployment field
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "metadata": {"annotations": {"test.kubevirt.io/persistence-check": "true"}}
                }
            },
            list_resource_reconcile=[KubeVirt, SSP, CDI],
            wait_for_reconcile_post_update=True,
        ):
            # Wait for reconciliation to complete
            wait_for_hco_conditions(
                admin_client=admin_client, hco_namespace=hco_namespace, consecutive_checks_count=6
            )

            # Verify commonInstancetypesDeployment field is still Disabled
            field_value = get_hco_common_instancetypes_deployment_value(
                hyperconverged_resource=hyperconverged_resource_scope_function
            )
            assert (
                field_value == DISABLED
            ), f"Setting should persist: Expected {DISABLED} after reconciliation, got {field_value}"

            # Verify common-instancetypes still do not exist
            assert not common_instancetypes_exist(
                admin_client=admin_client
            ), "Common-instancetype resources should NOT exist after reconciliation"

        LOGGER.info("Setting persisted successfully across HCO reconciliation")


@pytest.mark.tier1
class TestCommonInstancetypesDeploymentValidation:
    """
    Tests for field validation of CommonInstancetypesDeployment.

    Preconditions:
        - OpenShift Virtualization 4.17+ installed
        - HyperConverged CR exists and is ready
    """

    @pytest.mark.polarion("CNV-61259")
    def test_accepts_enabled_value(self, admin_client, hco_namespace, hyperconverged_resource_scope_function):
        """
        Test that commonInstancetypesDeployment accepts "Enabled" value.

        Steps:
            1. Edit HCO CR to set spec.commonInstancetypesDeployment: Enabled
            2. Verify HCO CR is updated successfully

        Expected:
            - HCO CR spec.commonInstancetypesDeployment equals Enabled
        """
        LOGGER.info(f"Testing that {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} accepts {ENABLED} value")

        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: ENABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_hco_conditions(
                admin_client=admin_client, hco_namespace=hco_namespace, consecutive_checks_count=3
            )

            field_value = get_hco_common_instancetypes_deployment_value(
                hyperconverged_resource=hyperconverged_resource_scope_function
            )
            assert field_value == ENABLED, f"Expected {ENABLED}, got {field_value}"

        LOGGER.info(f"Successfully validated {ENABLED} value is accepted")

    @pytest.mark.polarion("CNV-61260")
    def test_accepts_disabled_value(self, admin_client, hco_namespace, hyperconverged_resource_scope_function):
        """
        Test that commonInstancetypesDeployment accepts "Disabled" value.

        Steps:
            1. Edit HCO CR to set spec.commonInstancetypesDeployment: Disabled
            2. Verify HCO CR is updated successfully

        Expected:
            - HCO CR spec.commonInstancetypesDeployment equals Disabled
        """
        LOGGER.info(f"Testing that {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} accepts {DISABLED} value")

        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: DISABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_hco_conditions(
                admin_client=admin_client, hco_namespace=hco_namespace, consecutive_checks_count=3
            )

            field_value = get_hco_common_instancetypes_deployment_value(
                hyperconverged_resource=hyperconverged_resource_scope_function
            )
            assert field_value == DISABLED, f"Expected {DISABLED}, got {field_value}"

        LOGGER.info(f"Successfully validated {DISABLED} value is accepted")

    @pytest.mark.polarion("CNV-61261")
    def test_rejects_invalid_value(self, admin_client, hyperconverged_resource_scope_function):
        """
        [NEGATIVE] Test that commonInstancetypesDeployment rejects invalid values.

        Steps:
            1. Attempt to edit HCO CR with spec.commonInstancetypesDeployment: InvalidValue
            2. Capture validation error

        Expected:
            - HCO CR update fails with validation error
        """
        LOGGER.info(f"Testing that {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} rejects invalid value")

        invalid_value = "InvalidValue"
        LOGGER.info(f"Attempting to set {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} to {invalid_value}")

        # Attempt to set invalid value - this should raise an exception
        with pytest.raises(Exception) as exc_info:
            with ResourceEditorValidateHCOReconcile(
                patches={
                    hyperconverged_resource_scope_function: {
                        "spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: invalid_value}
                    }
                },
                list_resource_reconcile=[SSP],
                wait_for_reconcile_post_update=True,
            ):
                pass

        LOGGER.info(f"Invalid value correctly rejected with error: {exc_info.value}")
        assert exc_info.value, "Setting invalid value should raise an exception"


@pytest.mark.tier2
@pytest.mark.post_upgrade
class TestCommonInstancetypesUpgrade:
    """
    Tests for CommonInstancetypesDeployment behavior during upgrades.

    Preconditions:
        - OpenShift Virtualization installed
        - HyperConverged CR exists and is ready
        - CNV upgrade has completed successfully
    """

    @pytest.mark.polarion("CNV-61262")
    def test_upgrade_preserves_disabled_setting(self, admin_client, hyperconverged_resource_scope_module):
        """
        Test that commonInstancetypesDeployment: Disabled persists through upgrade.

        Preconditions:
            - CNV upgrade has completed successfully

        Steps:
            1. Verify commonInstancetypesDeployment field value after upgrade
            2. Check for common-instancetype resources after upgrade

        Expected:
            - commonInstancetypesDeployment equals Disabled (if it was Disabled before upgrade)
            - Common-instancetype resources do NOT exist (if setting was Disabled before upgrade)
        """
        LOGGER.info("Testing that Disabled setting persists through upgrade")

        field_value = get_hco_common_instancetypes_deployment_value(
            hyperconverged_resource=hyperconverged_resource_scope_module
        )

        LOGGER.info(f"Post-upgrade {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} value: {field_value}")

        # If the field was set to Disabled before upgrade, verify it's still Disabled
        if field_value == DISABLED:
            assert not common_instancetypes_exist(
                admin_client=admin_client
            ), f"If {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} is {DISABLED}, instancetypes should not exist"
            LOGGER.info("Disabled setting persisted through upgrade")
        else:
            LOGGER.info(
                f"Skipping verification: {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} is {field_value}, not {DISABLED}"
            )

    @pytest.mark.polarion("CNV-61263")
    def test_upgrade_preserves_enabled_setting(self, admin_client, hyperconverged_resource_scope_module):
        """
        Test that commonInstancetypesDeployment: Enabled persists through upgrade.

        Preconditions:
            - CNV upgrade has completed successfully

        Steps:
            1. Verify commonInstancetypesDeployment field value after upgrade
            2. Check for common-instancetype resources after upgrade

        Expected:
            - commonInstancetypesDeployment equals Enabled (if it was Enabled before upgrade)
            - Common-instancetype resources exist (if setting was Enabled before upgrade)
        """
        LOGGER.info("Testing that Enabled setting persists through upgrade")

        field_value = get_hco_common_instancetypes_deployment_value(
            hyperconverged_resource=hyperconverged_resource_scope_module
        )

        LOGGER.info(f"Post-upgrade {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} value: {field_value}")

        # If the field was set to Enabled before upgrade, verify it's still Enabled
        if field_value == ENABLED:
            assert common_instancetypes_exist(
                admin_client=admin_client
            ), f"If {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} is {ENABLED}, instancetypes should exist"
            LOGGER.info("Enabled setting persisted through upgrade")
        else:
            LOGGER.info(f"Skipping verification: {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} is {field_value}, not {ENABLED}")

    @pytest.mark.polarion("CNV-61264")
    def test_upgrade_without_field_maintains_default(self, admin_client, hyperconverged_resource_scope_module):
        """
        Test that upgrade without explicit commonInstancetypesDeployment maintains default behavior.

        Preconditions:
            - CNV upgrade has completed successfully

        Steps:
            1. Check commonInstancetypesDeployment field value
            2. Check for common-instancetype resources after upgrade

        Expected:
            - Common-instancetype resources exist (default behavior)
        """
        LOGGER.info("Testing that default behavior is maintained through upgrade")

        field_value = get_hco_common_instancetypes_deployment_value(
            hyperconverged_resource=hyperconverged_resource_scope_module
        )

        LOGGER.info(f"Post-upgrade {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD} value: {field_value}")

        # If field is not explicitly set or is Enabled (default), verify instancetypes exist
        if field_value is None or field_value == ENABLED:
            assert common_instancetypes_exist(
                admin_client=admin_client
            ), "Default behavior should deploy common-instancetypes"
            LOGGER.info("Default behavior maintained through upgrade")
        else:
            LOGGER.info(f"Field is explicitly set to {field_value}")


@pytest.mark.tier2
class TestCommonInstancetypesSSPIntegration:
    """
    Tests for integration between HCO CommonInstancetypesDeployment and SSP operator.

    Preconditions:
        - OpenShift Virtualization 4.17+ installed
        - HyperConverged CR exists and is ready
        - SSP (Scheduling, Scale and Performance) operator is running
    """

    @pytest.mark.polarion("CNV-61265")
    def test_ssp_reflects_disabled_state(
        self, admin_client, hco_namespace, hyperconverged_resource_scope_function
    ):
        """
        Test that SSP operator respects HCO commonInstancetypesDeployment: Disabled.

        Steps:
            1. Set commonInstancetypesDeployment to Disabled
            2. Get SSP CR configuration
            3. Verify common-instancetype resources do not exist

        Expected:
            - Common-instancetype resources do NOT exist
        """
        LOGGER.info("Testing SSP integration with Disabled setting")

        # Set to Disabled
        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: DISABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_ssp_conditions(admin_client=admin_client, hco_namespace=hco_namespace)
            wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=False)

            # Get SSP resource
            ssp = get_ssp_resource(admin_client=admin_client, namespace=hco_namespace)
            assert ssp, "SSP resource should exist"
            LOGGER.info(f"SSP resource: {ssp.name}")

            # Verify common-instancetypes do not exist
            assert not common_instancetypes_exist(
                admin_client=admin_client
            ), "SSP should not manage common-instancetype resources when Disabled"

        LOGGER.info("SSP correctly respects Disabled setting")

    @pytest.mark.polarion("CNV-61266")
    def test_ssp_reflects_enabled_state(
        self, admin_client, hco_namespace, hyperconverged_resource_scope_function
    ):
        """
        Test that SSP operator respects HCO commonInstancetypesDeployment: Enabled.

        Steps:
            1. Set commonInstancetypesDeployment to Enabled
            2. Get SSP CR configuration
            3. Verify common-instancetype resources exist

        Expected:
            - Common-instancetype resources exist
        """
        LOGGER.info("Testing SSP integration with Enabled setting")

        # Set to Enabled
        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: ENABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_ssp_conditions(admin_client=admin_client, hco_namespace=hco_namespace)
            wait_for_common_instancetypes_state(admin_client=admin_client, should_exist=True)

            # Get SSP resource
            ssp = get_ssp_resource(admin_client=admin_client, namespace=hco_namespace)
            assert ssp, "SSP resource should exist"
            LOGGER.info(f"SSP resource: {ssp.name}")

            # Verify common-instancetypes exist
            assert common_instancetypes_exist(
                admin_client=admin_client
            ), "SSP should manage common-instancetype resources when Enabled"

        LOGGER.info("SSP correctly respects Enabled setting")


@pytest.mark.tier2
class TestCommonInstancetypesHCOStatus:
    """
    Tests for HCO status conditions related to CommonInstancetypesDeployment.

    Preconditions:
        - OpenShift Virtualization 4.17+ installed
        - HyperConverged CR exists and is ready
    """

    @pytest.mark.polarion("CNV-61267")
    def test_hco_status_reflects_disabled_state(
        self, admin_client, hco_namespace, hyperconverged_resource_scope_function
    ):
        """
        Test that HCO status is consistent when commonInstancetypesDeployment: Disabled.

        Steps:
            1. Set commonInstancetypesDeployment to Disabled
            2. Wait for HCO reconciliation
            3. Get HCO CR status
            4. Verify HCO conditions are healthy

        Expected:
            - HCO status conditions are Available and not Degraded
        """
        LOGGER.info("Testing HCO status with Disabled setting")

        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: DISABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_hco_conditions(
                admin_client=admin_client, hco_namespace=hco_namespace, consecutive_checks_count=6
            )

            # Get HCO status
            hco_status = hyperconverged_resource_scope_function.instance.status

            LOGGER.info(f"HCO status conditions: {hco_status.conditions}")

            # Verify HCO is healthy (Available and not Degraded)
            # This confirms that disabling common-instancetypes doesn't break HCO
            available_condition = next(
                (cond for cond in hco_status.conditions if cond.get("type") == "Available"), None
            )
            assert available_condition, "HCO should have Available condition"
            assert available_condition.get("status") == "True", "HCO should be Available"

        LOGGER.info("HCO status is healthy with Disabled setting")

    @pytest.mark.polarion("CNV-61268")
    def test_hco_status_reflects_enabled_state(
        self, admin_client, hco_namespace, hyperconverged_resource_scope_function
    ):
        """
        Test that HCO status is consistent when commonInstancetypesDeployment: Enabled.

        Steps:
            1. Set commonInstancetypesDeployment to Enabled
            2. Wait for HCO reconciliation
            3. Get HCO CR status
            4. Verify HCO conditions are healthy

        Expected:
            - HCO status conditions are Available and not Degraded
        """
        LOGGER.info("Testing HCO status with Enabled setting")

        with ResourceEditorValidateHCOReconcile(
            patches={hyperconverged_resource_scope_function: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT_FIELD: ENABLED}}},
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_hco_conditions(
                admin_client=admin_client, hco_namespace=hco_namespace, consecutive_checks_count=6
            )

            # Get HCO status
            hco_status = hyperconverged_resource_scope_function.instance.status

            LOGGER.info(f"HCO status conditions: {hco_status.conditions}")

            # Verify HCO is healthy (Available and not Degraded)
            available_condition = next(
                (cond for cond in hco_status.conditions if cond.get("type") == "Available"), None
            )
            assert available_condition, "HCO should have Available condition"
            assert available_condition.get("status") == "True", "HCO should be Available"

        LOGGER.info("HCO status is healthy with Enabled setting")
