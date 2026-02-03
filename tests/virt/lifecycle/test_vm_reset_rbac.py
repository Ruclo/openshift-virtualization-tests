# -*- coding: utf-8 -*-

"""
VirtualMachineInstance Reset RBAC Tests

STP Reference: https://issues.redhat.com/browse/VIRTSTRAT-357

This module contains tests for RBAC permission enforcement on the VMI reset
subresource, validating that appropriate permissions are required and enforced
for reset operations.
"""

import logging

import pytest
from kubernetes.dynamic import DynamicClient
from ocp_resources.cluster_role import ClusterRole

from utilities.constants import TIMEOUT_5MIN
from utilities.virt import VirtualMachineForTests, wait_for_ssh_connectivity

pytestmark = pytest.mark.gating

LOGGER = logging.getLogger(__name__)


class TestVMIResetRBAC:
    """
    Tests for VMI reset RBAC permissions.

    Preconditions:
        - CNV deployment with reset subresource support
        - RBAC manifests include virtualmachineinstances/reset permissions
        - Running VirtualMachineInstance
    """

    @pytest.mark.polarion("VIRTSTRAT-357-12")
    def test_user_with_edit_role_can_reset(
        self, running_alpine_vmi: VirtualMachineForTests, test_user_with_edit_role: DynamicClient
    ) -> None:
        """
        Test that a user with 'edit' role can reset a VMI in their namespace.

        Related: TS-04, AC-5

        Preconditions:
            - Test user with 'edit' ClusterRole binding in test namespace
            - User has valid kubeconfig

        Steps:
            1. Switch to test user context
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Restore admin context

        Expected:
            - Reset API call succeeds with HTTP 200
            - VMI reset operation completes successfully

        Args:
            running_alpine_vmi: Running Alpine VM fixture
            test_user_with_edit_role: Test user with edit role
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing reset with user having edit role on VMI: {vm.vmi.name}")

        from ocp_resources.virtual_machine_instance import VirtualMachineInstance

        user_vmi = VirtualMachineInstance(
            name=vm.vmi.name,
            namespace=vm.namespace,
            client=test_user_with_edit_role,
        )

        LOGGER.info("User with edit role calling reset()")
        user_vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        assert vm.vmi.instance.status.phase == "Running", (
            f"VMI should be running after reset. Current phase: {vm.vmi.instance.status.phase}"
        )

        LOGGER.info("User with edit role successfully reset VMI")

    @pytest.mark.polarion("VIRTSTRAT-357-13")
    def test_user_with_admin_role_can_reset(
        self, running_alpine_vmi: VirtualMachineForTests, test_user_with_admin_role: DynamicClient
    ) -> None:
        """
        Test that a user with 'admin' role can reset a VMI.

        Related: AC-5

        Preconditions:
            - Test user with 'admin' ClusterRole binding in test namespace
            - User has valid kubeconfig

        Steps:
            1. Switch to test user context
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Restore admin context

        Expected:
            - Reset API call succeeds with HTTP 200
            - VMI reset operation completes successfully

        Args:
            running_alpine_vmi: Running Alpine VM fixture
            test_user_with_admin_role: Test user with admin role
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing reset with user having admin role on VMI: {vm.vmi.name}")

        from ocp_resources.virtual_machine_instance import VirtualMachineInstance

        user_vmi = VirtualMachineInstance(
            name=vm.vmi.name,
            namespace=vm.namespace,
            client=test_user_with_admin_role,
        )

        LOGGER.info("User with admin role calling reset()")
        user_vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        assert vm.vmi.instance.status.phase == "Running", (
            f"VMI should be running after reset. Current phase: {vm.vmi.instance.status.phase}"
        )

        LOGGER.info("User with admin role successfully reset VMI")

    @pytest.mark.polarion("VIRTSTRAT-357-14")
    def test_user_with_view_role_cannot_reset(
        self, running_alpine_vmi: VirtualMachineForTests, test_user_with_view_role: DynamicClient
    ) -> None:
        """
        [NEGATIVE] Test that a user with only 'view' role cannot reset a VMI.

        Related: TS-04, AC-5

        Preconditions:
            - Test user with 'view' ClusterRole binding in test namespace
            - User has valid kubeconfig

        Steps:
            1. Switch to test user context
            2. Attempt to issue PUT request to /virtualmachineinstances/{name}/reset
            3. Restore admin context

        Expected:
            - Reset API call fails with HTTP 403 Forbidden
            - Error message indicates insufficient permissions

        Args:
            running_alpine_vmi: Running Alpine VM fixture
            test_user_with_view_role: Test user with view role
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing reset denial with user having view role on VMI: {vm.vmi.name}")

        from ocp_resources.virtual_machine_instance import VirtualMachineInstance

        user_vmi = VirtualMachineInstance(
            name=vm.vmi.name,
            namespace=vm.namespace,
            client=test_user_with_view_role,
        )

        LOGGER.info("User with view role attempting reset()")
        with pytest.raises(Exception) as exc_info:
            user_vmi.reset()

        LOGGER.info(f"Reset denied as expected: {exc_info.value}")

        error_message = str(exc_info.value).lower()
        assert any(
            keyword in error_message for keyword in ["forbidden", "403", "permission", "denied"]
        ), f"Error should indicate permission denied. Got: {exc_info.value}"

        LOGGER.info("User with view role correctly denied reset permission")

    @pytest.mark.polarion("VIRTSTRAT-357-15")
    def test_user_without_reset_permission_cannot_reset(
        self, running_alpine_vmi: VirtualMachineForTests, test_user_with_custom_role: DynamicClient
    ) -> None:
        """
        [NEGATIVE] Test that a user without virtualmachineinstances/reset permission cannot reset.

        Related: AC-5

        Preconditions:
            - Custom role with VMI read/write but NOT reset permission
            - Test user with custom role binding
            - User has valid kubeconfig

        Steps:
            1. Switch to test user context
            2. Attempt to issue PUT request to /virtualmachineinstances/{name}/reset
            3. Restore admin context

        Expected:
            - Reset API call fails with HTTP 403 Forbidden
            - Error message indicates missing virtualmachineinstances/reset permission

        Args:
            running_alpine_vmi: Running Alpine VM fixture
            test_user_with_custom_role: Test user with custom role (no reset permission)
        """
        vm = running_alpine_vmi
        LOGGER.info(
            f"Testing reset denial with user missing reset permission on VMI: {vm.vmi.name}"
        )

        from ocp_resources.virtual_machine_instance import VirtualMachineInstance

        user_vmi = VirtualMachineInstance(
            name=vm.vmi.name,
            namespace=vm.namespace,
            client=test_user_with_custom_role,
        )

        LOGGER.info("User without reset permission attempting reset()")
        with pytest.raises(Exception) as exc_info:
            user_vmi.reset()

        LOGGER.info(f"Reset denied as expected: {exc_info.value}")

        error_message = str(exc_info.value).lower()
        assert any(
            keyword in error_message for keyword in ["forbidden", "403", "permission", "denied"]
        ), f"Error should indicate permission denied. Got: {exc_info.value}"

        LOGGER.info("User without reset permission correctly denied")

    @pytest.mark.polarion("VIRTSTRAT-357-16")
    def test_reset_permission_in_admin_clusterrole(self, admin_client: DynamicClient) -> None:
        """
        Test that the 'admin' ClusterRole includes virtualmachineinstances/reset permission.

        Related: AC-5

        Steps:
            1. Retrieve 'admin' ClusterRole definition
            2. Check rules for virtualmachineinstances/reset verb

        Expected:
            - ClusterRole contains rule with resource 'virtualmachineinstances/reset'
            - Verb 'update' or '*' is present for the resource

        Args:
            admin_client: Admin Kubernetes client
        """
        LOGGER.info("Checking 'admin' ClusterRole for reset permission")

        admin_role = ClusterRole(name="admin", client=admin_client)
        admin_role.wait_for_status(status=admin_role.Status.READY, timeout=30)

        rules = admin_role.instance.rules
        LOGGER.info(f"Found {len(rules)} rules in admin ClusterRole")

        has_reset_permission = False
        for rule in rules:
            api_groups = rule.get("apiGroups", [])
            resources = rule.get("resources", [])
            verbs = rule.get("verbs", [])

            if "kubevirt.io" in api_groups or "subresources.kubevirt.io" in api_groups:
                if "virtualmachineinstances/reset" in resources or "*" in resources:
                    if "update" in verbs or "*" in verbs:
                        has_reset_permission = True
                        LOGGER.info(
                            f"Found reset permission: apiGroups={api_groups}, "
                            f"resources={resources}, verbs={verbs}"
                        )
                        break

        assert has_reset_permission, (
            "Admin ClusterRole should include virtualmachineinstances/reset permission"
        )

        LOGGER.info("Admin ClusterRole correctly includes reset permission")

    @pytest.mark.polarion("VIRTSTRAT-357-17")
    def test_reset_permission_in_edit_clusterrole(self, admin_client: DynamicClient) -> None:
        """
        Test that the 'edit' ClusterRole includes virtualmachineinstances/reset permission.

        Related: AC-5

        Steps:
            1. Retrieve 'edit' ClusterRole definition
            2. Check rules for virtualmachineinstances/reset verb

        Expected:
            - ClusterRole contains rule with resource 'virtualmachineinstances/reset'
            - Verb 'update' or '*' is present for the resource

        Args:
            admin_client: Admin Kubernetes client
        """
        LOGGER.info("Checking 'edit' ClusterRole for reset permission")

        edit_role = ClusterRole(name="edit", client=admin_client)
        edit_role.wait_for_status(status=edit_role.Status.READY, timeout=30)

        rules = edit_role.instance.rules
        LOGGER.info(f"Found {len(rules)} rules in edit ClusterRole")

        has_reset_permission = False
        for rule in rules:
            api_groups = rule.get("apiGroups", [])
            resources = rule.get("resources", [])
            verbs = rule.get("verbs", [])

            if "kubevirt.io" in api_groups or "subresources.kubevirt.io" in api_groups:
                if "virtualmachineinstances/reset" in resources or "*" in resources:
                    if "update" in verbs or "*" in verbs:
                        has_reset_permission = True
                        LOGGER.info(
                            f"Found reset permission: apiGroups={api_groups}, "
                            f"resources={resources}, verbs={verbs}"
                        )
                        break

        assert has_reset_permission, (
            "Edit ClusterRole should include virtualmachineinstances/reset permission"
        )

        LOGGER.info("Edit ClusterRole correctly includes reset permission")
