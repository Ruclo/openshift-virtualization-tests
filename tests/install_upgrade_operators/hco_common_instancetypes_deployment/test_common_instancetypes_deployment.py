"""
Common-Instancetypes Deployment Configuration Tests

STP Reference: https://issues.redhat.com/browse/CNV-61256

This module contains tests for the commonInstancetypesDeployment field
in the HyperConverged CR spec, verifying that users can enable or disable
the deployment of common instance types via HCO configuration.
"""

import logging

import pytest
from ocp_resources.resource import Resource
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from timeout_sampler import TimeoutSampler

from tests.install_upgrade_operators.hco_common_instancetypes_deployment.conftest import (
    COMMON_INSTANCETYPE_VENDOR_LABEL,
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

LOGGER = logging.getLogger(__name__)

pytestmark = [pytest.mark.sno, pytest.mark.arm64, pytest.mark.s390x]


def get_common_instancetypes(admin_client):
    """Returns a list of common VirtualMachineClusterInstancetype resources."""
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_VENDOR_LABEL,
        )
    )


def wait_for_common_instancetypes_present(admin_client):
    """Waits until common instancetype resources are present in the cluster."""
    LOGGER.info("Waiting for common instancetype resources to be deployed")
    for sample in TimeoutSampler(
        wait_timeout=TIMEOUT_5MIN,
        sleep=10,
        func=get_common_instancetypes,
        admin_client=admin_client,
    ):
        if sample:
            LOGGER.info(f"Found {len(sample)} common instancetype resources")
            return sample


def wait_for_common_instancetypes_removed(admin_client):
    """Waits until common instancetype resources are removed from the cluster."""
    LOGGER.info("Waiting for common instancetype resources to be removed")
    for sample in TimeoutSampler(
        wait_timeout=TIMEOUT_5MIN,
        sleep=10,
        func=get_common_instancetypes,
        admin_client=admin_client,
    ):
        if not sample:
            LOGGER.info("All common instancetype resources have been removed")
            return


class TestCommonInstancetypesDeployment:
    """
    Tests for common-instancetypes deployment configuration via HCO CR.

    Preconditions:
        - OpenShift Virtualization installed with HCO version supporting commonInstancetypesDeployment
        - HCO CR accessible and reconciling normally
        - Common-instancetype resources (VirtualMachineClusterInstancetype) deployed by default
    """

    @pytest.mark.polarion("CNV-61256")
    def test_default_common_instancetypes_deployed(
        self,
        admin_client,
        common_instancetypes_list,
    ):
        """
        Test that common-instancetypes are deployed by default when commonInstancetypesDeployment is not explicitly set.

        Steps:
            1. Verify commonInstancetypesDeployment is not explicitly set or defaults to Enabled in the HCO CR spec

        Expected:
            - VirtualMachineClusterInstancetype resources exist in the cluster
        """
        assert common_instancetypes_list, (
            "Common VirtualMachineClusterInstancetype resources should be deployed by default"
        )

    @pytest.mark.polarion("CNV-61256")
    def test_disable_common_instancetypes_deployment(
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
            1. Patch HCO CR spec with commonInstancetypesDeployment: Disabled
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
            wait_for_reconcile_post_update=True,
        ):
            wait_for_common_instancetypes_removed(admin_client=admin_client)
            instancetypes = get_common_instancetypes(admin_client=admin_client)
            assert not instancetypes, (
                f"Common instancetype resources should be removed when deployment is disabled, "
                f"but found: {[instance.name for instance in instancetypes]}"
            )

    @pytest.mark.polarion("CNV-61256")
    @pytest.mark.usefixtures("disabled_common_instancetypes_deployment")
    def test_enable_common_instancetypes_deployment(
        self,
        admin_client,
        hco_namespace,
        hyperconverged_resource_scope_function,
    ):
        """
        Test that setting commonInstancetypesDeployment to Enabled deploys common-instancetype resources.

        Preconditions:
            - commonInstancetypesDeployment is set to Disabled
            - Common-instancetype resources are not present in the cluster

        Steps:
            1. Patch HCO CR spec with commonInstancetypesDeployment: Enabled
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
            wait_for_reconcile_post_update=True,
        ):
            instancetypes = wait_for_common_instancetypes_present(admin_client=admin_client)
            assert instancetypes, "Common instancetype resources should be deployed when deployment is enabled"

    @pytest.mark.polarion("CNV-61256")
    @pytest.mark.usefixtures("disabled_common_instancetypes_deployment")
    def test_disabled_setting_persists_after_reconciliation(
        self,
        admin_client,
        hco_namespace,
    ):
        """
        Test that the Disabled setting persists after an HCO reconciliation cycle.

        Preconditions:
            - commonInstancetypesDeployment is set to Disabled
            - Common-instancetype resources are not present in the cluster

        Steps:
            1. Trigger HCO reconciliation by modifying an unrelated HCO spec field
            2. Wait for HCO reconciliation to complete
            3. Check commonInstancetypesDeployment value in HCO CR spec

        Expected:
            - commonInstancetypesDeployment equals "Disabled" in HCO CR spec
        """
        wait_for_hco_conditions(admin_client=admin_client, hco_namespace=hco_namespace)
        hco_spec = get_hco_spec(admin_client=admin_client, hco_namespace=hco_namespace)
        deployment_value = hco_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT_KEY)
        assert deployment_value == COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED, (
            f"commonInstancetypesDeployment should be '{COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED}' "
            f"after reconciliation, but got: '{deployment_value}'"
        )
