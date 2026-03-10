"""
Common-Instancetypes Deployment Configuration Tests

STP Reference: https://issues.redhat.com/browse/CNV-61256

This module contains tests for the commonInstancetypesDeployment field
in the HyperConverged CR spec, which controls whether common-instancetypes
are deployed by HCO.
"""

import logging

import pytest
from ocp_resources.ssp import SSP

from tests.install_upgrade_operators.common_instancetypes_deployment.conftest import (
    COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED_SPEC,
    get_common_cluster_instancetypes,
    get_common_cluster_preferences,
    wait_for_common_instancetypes_deployed,
    wait_for_common_instancetypes_removed,
)
from utilities.hco import ResourceEditorValidateHCOReconcile, wait_for_hco_conditions

LOGGER = logging.getLogger(__name__)

pytestmark = [pytest.mark.sno, pytest.mark.arm64, pytest.mark.s390x, pytest.mark.iuo]


class TestCommonInstancetypesDeployment:
    """
    Tests for common-instancetypes deployment configuration via HCO CR.

    Preconditions:
        - OpenShift Virtualization installed with HCO supporting commonInstancetypesDeployment field
        - HCO CR accessible via admin client
    """

    def test_common_instancetypes_deployed_by_default(
        self,
        admin_client,
    ):
        """
        Test that common-instancetypes are deployed by default when
        commonInstancetypesDeployment is not explicitly set.

        Steps:
            1. List VirtualMachineClusterInstancetype resources with common vendor label

        Expected:
            - Common VirtualMachineClusterInstancetype resources exist in the cluster
        """
        LOGGER.info("Verifying common instancetypes are deployed by default.")
        common_instancetypes = get_common_cluster_instancetypes(admin_client=admin_client)
        common_preferences = get_common_cluster_preferences(admin_client=admin_client)
        assert common_instancetypes, "Common VirtualMachineClusterInstancetype resources should exist by default"
        assert common_preferences, "Common VirtualMachineClusterPreference resources should exist by default"

    @pytest.mark.usefixtures("disabled_common_instancetypes_deployment")
    def test_disable_common_instancetypes(
        self,
        admin_client,
    ):
        """
        Test that setting commonInstancetypesDeployment to Disabled removes
        common-instancetypes from the cluster.

        Preconditions:
            - Common-instancetypes are currently deployed (default state)

        Steps:
            1. Patch HCO CR to set commonInstancetypesDeployment to Disabled
            2. Wait for HCO reconciliation to complete
            3. List VirtualMachineClusterInstancetype resources in the cluster

        Expected:
            - Common VirtualMachineClusterInstancetype resources do NOT exist in the cluster
        """
        LOGGER.info("Verifying common instancetypes are removed after disabling deployment.")
        wait_for_common_instancetypes_removed(admin_client=admin_client)
        common_instancetypes = get_common_cluster_instancetypes(admin_client=admin_client)
        assert not common_instancetypes, (
            f"Common VirtualMachineClusterInstancetype resources should not exist when "
            f"deployment is disabled, found: {[instancetype.name for instancetype in common_instancetypes]}"
        )

    def test_enable_common_instancetypes(
        self,
        admin_client,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that setting commonInstancetypesDeployment to Enabled deploys
        common-instancetypes in the cluster.

        Preconditions:
            - Common-instancetypes deployment is currently Disabled

        Steps:
            1. Patch HCO CR to set commonInstancetypesDeployment to Disabled
            2. Wait for common instancetypes to be removed
            3. Patch HCO CR to set commonInstancetypesDeployment to Enabled
            4. Wait for HCO reconciliation to complete
            5. List VirtualMachineClusterInstancetype resources in the cluster

        Expected:
            - Common VirtualMachineClusterInstancetype resources exist in the cluster
        """
        LOGGER.info("Disabling common instancetypes deployment first.")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED_SPEC
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            wait_for_common_instancetypes_removed(admin_client=admin_client)

        LOGGER.info("Re-enabling common instancetypes deployment.")
        wait_for_common_instancetypes_deployed(admin_client=admin_client)
        common_instancetypes = get_common_cluster_instancetypes(admin_client=admin_client)
        assert common_instancetypes, (
            "Common VirtualMachineClusterInstancetype resources should exist after enabling deployment"
        )

    @pytest.mark.usefixtures("disabled_common_instancetypes_deployment")
    def test_disabled_setting_persists_after_reconciliation(
        self,
        admin_client,
        hco_namespace,
    ):
        """
        Test that the Disabled setting for commonInstancetypesDeployment
        persists after HCO reconciliation is triggered.

        Preconditions:
            - commonInstancetypesDeployment is set to Disabled
            - Common-instancetypes are not deployed

        Steps:
            1. Wait for common instancetypes to be removed
            2. Trigger HCO reconciliation by waiting for stable conditions
            3. List VirtualMachineClusterInstancetype resources in the cluster

        Expected:
            - Common VirtualMachineClusterInstancetype resources do NOT exist in the cluster
        """
        LOGGER.info("Verifying common instancetypes are removed after disabling deployment.")
        wait_for_common_instancetypes_removed(admin_client=admin_client)

        LOGGER.info("Triggering HCO reconciliation check and verifying setting persistence.")
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)

        common_instancetypes = get_common_cluster_instancetypes(admin_client=admin_client)
        assert not common_instancetypes, (
            f"Common VirtualMachineClusterInstancetype resources should remain absent after "
            f"reconciliation, found: {[instancetype.name for instancetype in common_instancetypes]}"
        )
