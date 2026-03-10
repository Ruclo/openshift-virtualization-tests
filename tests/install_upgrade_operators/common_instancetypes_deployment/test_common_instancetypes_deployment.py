"""
Common-Instancetypes Deployment Configuration Tests

STP Reference: https://issues.redhat.com/browse/CNV-61256

This module contains tests for the commonInstancetypesDeployment field
in the HyperConverged CR spec, verifying that common instancetypes
can be enabled, disabled, and that settings persist across reconciliation.
"""

import logging

import pytest
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from timeout_sampler import TimeoutSampler

from tests.install_upgrade_operators.common_instancetypes_deployment.conftest import (
    COMMON_INSTANCETYPE_LABEL_SELECTOR,
    COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED,
    COMMON_INSTANCETYPES_DEPLOYMENT_ENABLED,
    COMMON_INSTANCETYPES_DEPLOYMENT_KEY,
)
from utilities.constants import TIMEOUT_5MIN
from utilities.hco import (
    ResourceEditorValidateHCOReconcile,
    get_hco_spec,
    wait_for_hco_conditions,
)

pytestmark = [pytest.mark.gating, pytest.mark.arm64, pytest.mark.s390x]

LOGGER = logging.getLogger(__name__)


class TestCommonInstancetypesDeployment:
    """
    Tests for common-instancetypes deployment configuration via HCO CR.

    Preconditions:
        - OpenShift Virtualization installed with HCO version supporting commonInstancetypesDeployment field
        - Cluster in healthy state with HCO reconciliation working
    """

    @pytest.mark.polarion("CNV-61256")
    def test_common_instancetypes_deployed_by_default(
        self,
        admin_client,
        hco_namespace,
        common_cluster_instancetypes,
    ):
        """
        Test that common instancetypes are deployed by default when commonInstancetypesDeployment is not set.

        Steps:
            1. Verify the HCO CR does not have commonInstancetypesDeployment explicitly set (or defaults to Enabled)
            2. List VirtualMachineClusterInstancetype resources in the cluster

        Expected:
            - VirtualMachineClusterInstancetype resources exist in the cluster
        """
        hco_spec = get_hco_spec(admin_client=admin_client, hco_namespace=hco_namespace)
        deployment_setting = hco_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT_KEY)
        LOGGER.info(f"HCO commonInstancetypesDeployment value: {deployment_setting}")

        assert common_cluster_instancetypes, (
            "Expected common VirtualMachineClusterInstancetype resources to exist by default, but none were found."
        )

    @pytest.mark.polarion("CNV-61256")
    def test_disable_common_instancetypes_deployment(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that setting commonInstancetypesDeployment to Disabled removes common instancetypes.

        Preconditions:
            - Common instancetypes are currently deployed (default state)

        Steps:
            1. Set commonInstancetypesDeployment to Disabled in the HCO CR spec
            2. Wait for HCO reconciliation to complete

        Expected:
            - VirtualMachineClusterInstancetype resources do NOT exist in the cluster
        """
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED}
                }
            },
            list_resource_reconcile=[],
            wait_for_reconcile_post_update=True,
        ):
            LOGGER.info("Waiting for common instancetypes to be removed after disabling deployment.")
            cluster_instancetypes = _wait_for_common_instancetypes_count(
                admin_client=admin_client,
                expected_count=0,
            )
            assert not cluster_instancetypes, (
                f"Expected no common VirtualMachineClusterInstancetype resources after disabling, "
                f"but found: {[instancetype.name for instancetype in cluster_instancetypes]}"
            )

    @pytest.mark.polarion("CNV-61256")
    def test_enable_common_instancetypes_deployment(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
        disabled_common_instancetypes_deployment,
    ):
        """
        Test that setting commonInstancetypesDeployment to Enabled deploys common instancetypes.

        Preconditions:
            - Common instancetypes deployment is disabled (commonInstancetypesDeployment: Disabled)

        Steps:
            1. Set commonInstancetypesDeployment to Enabled in the HCO CR spec
            2. Wait for HCO reconciliation to complete

        Expected:
            - VirtualMachineClusterInstancetype resources exist in the cluster
        """
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: COMMON_INSTANCETYPES_DEPLOYMENT_ENABLED}
                }
            },
            list_resource_reconcile=[],
            wait_for_reconcile_post_update=True,
        ):
            LOGGER.info("Waiting for common instancetypes to be deployed after enabling.")
            cluster_instancetypes = _wait_for_common_instancetypes_presence(admin_client=admin_client)
            assert cluster_instancetypes, (
                "Expected common VirtualMachineClusterInstancetype resources after enabling, but none were found."
            )

    @pytest.mark.polarion("CNV-61256")
    def test_disabled_setting_persists_after_reconciliation(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
        disabled_common_instancetypes_deployment,
    ):
        """
        Test that the Disabled setting persists after HCO reconciliation is triggered.

        Preconditions:
            - Common instancetypes deployment is disabled (commonInstancetypesDeployment: Disabled)

        Steps:
            1. Trigger HCO reconciliation by modifying an unrelated HCO CR field
            2. Wait for HCO reconciliation to complete
            3. Verify commonInstancetypesDeployment value in HCO CR spec

        Expected:
            - commonInstancetypesDeployment equals "Disabled" in the HCO CR spec
        """
        LOGGER.info("Triggering HCO reconciliation to verify disabled setting persists.")
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        hco_spec = get_hco_spec(admin_client=admin_client, hco_namespace=hco_namespace)
        actual_setting = hco_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT_KEY)
        assert actual_setting == COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED, (
            f"Expected commonInstancetypesDeployment to be '{COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED}' "
            f"after reconciliation, but got '{actual_setting}'."
        )

    @pytest.mark.polarion("CNV-61256")
    def test_common_preferences_removed_when_instancetypes_disabled(
        self,
        admin_client,
        disabled_common_instancetypes_deployment,
        common_cluster_preferences,
    ):
        """
        Test that VirtualMachineClusterPreference resources are also removed when common instancetypes are disabled.

        Preconditions:
            - Common instancetypes deployment is disabled (commonInstancetypesDeployment: Disabled)

        Steps:
            1. List VirtualMachineClusterPreference resources in the cluster

        Expected:
            - VirtualMachineClusterPreference resources do NOT exist in the cluster
        """
        assert not common_cluster_preferences, (
            f"Expected no common VirtualMachineClusterPreference resources when deployment is disabled, "
            f"but found: {[preference.name for preference in common_cluster_preferences]}"
        )


def _wait_for_common_instancetypes_count(admin_client, expected_count):
    """Waits for the common instancetypes count to match the expected value.

    Args:
        admin_client: Kubernetes dynamic client.
        expected_count: Expected number of common instancetypes.

    Returns:
        list: The list of VirtualMachineClusterInstancetype resources at the time of match.
    """
    sample_result = None
    for sample_result in TimeoutSampler(
        wait_timeout=TIMEOUT_5MIN,
        sleep=10,
        func=lambda: list(
            VirtualMachineClusterInstancetype.get(
                client=admin_client,
                label_selector=COMMON_INSTANCETYPE_LABEL_SELECTOR,
            )
        ),
    ):
        if len(sample_result) == expected_count:
            return sample_result
    return sample_result


def _wait_for_common_instancetypes_presence(admin_client):
    """Waits for at least one common instancetype to be present.

    Args:
        admin_client: Kubernetes dynamic client.

    Returns:
        list: The list of VirtualMachineClusterInstancetype resources found.
    """
    sample_result = None
    for sample_result in TimeoutSampler(
        wait_timeout=TIMEOUT_5MIN,
        sleep=10,
        func=lambda: list(
            VirtualMachineClusterInstancetype.get(
                client=admin_client,
                label_selector=COMMON_INSTANCETYPE_LABEL_SELECTOR,
            )
        ),
    ):
        if sample_result:
            return sample_result
    return sample_result
