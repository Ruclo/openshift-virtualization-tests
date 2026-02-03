# -*- coding: utf-8 -*-

"""
VirtualMachineInstance Reset API Tests

STP Reference: https://issues.redhat.com/browse/VIRTSTRAT-357

This module contains tests for the VMI reset subresource API endpoint
(/virtualmachineinstances/{name}/reset) and validates core reset functionality
including guest reboots, UID preservation, and proper integration with
virt-handler and virt-launcher components.
"""

import logging

import pytest
from utilities.virt import VirtualMachineForTests, wait_for_ssh_connectivity

from tests.virt.lifecycle.conftest import get_boot_time_from_vm, get_vmi_launcher_pod
from utilities.constants import TIMEOUT_5MIN

pytestmark = pytest.mark.gating

LOGGER = logging.getLogger(__name__)


class TestVMIResetAPI:
    """
    Tests for VMI reset via subresource API.

    Preconditions:
        - CNV deployment with reset subresource support
        - Test cluster meets minimum environment requirements (3-node cluster)
        - Running VirtualMachineInstance with Alpine Linux
        - VMI is SSH accessible
        - Boot time tracking enabled in the guest
    """

    @pytest.mark.polarion("VIRTSTRAT-357-01")
    def test_reset_running_vmi_via_api(self, running_alpine_vmi: VirtualMachineForTests) -> None:
        """
        Test that a running VMI can be reset via the subresource API and guest reboots.

        Related: TS-01, AC-1, AC-2, AC-3

        Steps:
            1. Record current boot time from the running VMI
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Wait for VMI to become accessible again
            4. Record new boot time from the VMI

        Expected:
            - Reset API call succeeds with HTTP 200
            - VMI remains in Running state
            - Boot time is different (guest rebooted)
            - VMI is SSH accessible after reset

        Args:
            running_alpine_vmi: Running Alpine VM fixture
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing reset API on VMI: {vm.name}")

        initial_boot_time = get_boot_time_from_vm(vm=vm)
        LOGGER.info(f"Initial boot time: {initial_boot_time}")

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        new_boot_time = get_boot_time_from_vm(vm=vm)
        LOGGER.info(f"Boot time after reset: {new_boot_time}")

        assert new_boot_time != initial_boot_time, (
            f"Boot time should change after reset. "
            f"Before: {initial_boot_time}, After: {new_boot_time}"
        )

        assert vm.vmi.instance.status.phase == "Running", (
            f"VMI should remain in Running state. Current phase: {vm.vmi.instance.status.phase}"
        )

        LOGGER.info("Reset API test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-02")
    def test_vmi_uid_unchanged_after_reset(self, running_alpine_vmi: VirtualMachineForTests) -> None:
        """
        Test that VMI UID remains unchanged after reset operation.

        Related: TS-03, AC-2

        Steps:
            1. Record VMI UID before reset
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Wait for reset to complete
            4. Retrieve VMI UID after reset

        Expected:
            - VMI UID before reset equals VMI UID after reset

        Args:
            running_alpine_vmi: Running Alpine VM fixture
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing VMI UID preservation for: {vm.name}")

        vmi_uid_before = vm.vmi.instance.metadata.uid
        LOGGER.info(f"VMI UID before reset: {vmi_uid_before}")

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        vmi_uid_after = vm.vmi.instance.metadata.uid
        LOGGER.info(f"VMI UID after reset: {vmi_uid_after}")

        assert vmi_uid_before == vmi_uid_after, (
            f"VMI UID should not change after reset. "
            f"Before: {vmi_uid_before}, After: {vmi_uid_after}"
        )

        LOGGER.info("VMI UID preservation test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-03")
    def test_pod_not_rescheduled_after_reset(
        self, running_alpine_vmi: VirtualMachineForTests, namespace
    ) -> None:
        """
        Test that the virt-launcher pod is not rescheduled during reset.

        Related: AC-2

        Steps:
            1. Record virt-launcher pod name and UID before reset
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Wait for reset to complete
            4. Retrieve virt-launcher pod name and UID after reset

        Expected:
            - Pod name before reset equals pod name after reset
            - Pod UID before reset equals pod UID after reset

        Args:
            running_alpine_vmi: Running Alpine VM fixture
            namespace: Test namespace
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing pod non-rescheduling for VMI: {vm.name}")

        launcher_pod_before = get_vmi_launcher_pod(vmi=vm.vmi, namespace=namespace.name)
        pod_name_before = launcher_pod_before.name
        pod_uid_before = launcher_pod_before.instance.metadata.uid
        LOGGER.info(f"Launcher pod before reset: {pod_name_before}, UID: {pod_uid_before}")

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        launcher_pod_after = get_vmi_launcher_pod(vmi=vm.vmi, namespace=namespace.name)
        pod_name_after = launcher_pod_after.name
        pod_uid_after = launcher_pod_after.instance.metadata.uid
        LOGGER.info(f"Launcher pod after reset: {pod_name_after}, UID: {pod_uid_after}")

        assert pod_name_before == pod_name_after, (
            f"Pod name should not change after reset. "
            f"Before: {pod_name_before}, After: {pod_name_after}"
        )

        assert pod_uid_before == pod_uid_after, (
            f"Pod UID should not change after reset. "
            f"Before: {pod_uid_before}, After: {pod_uid_after}"
        )

        LOGGER.info("Pod non-rescheduling test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-04")
    def test_boot_time_changes_after_reset(self, running_alpine_vmi: VirtualMachineForTests) -> None:
        """
        Test that the guest OS boot time changes after reset, confirming actual reboot.

        Related: TS-11, AC-1

        Steps:
            1. Execute 'uptime -s' command on the VMI to get boot time
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Wait for VMI to become accessible
            4. Execute 'uptime -s' command again on the VMI

        Expected:
            - Boot time after reset is different from boot time before reset
            - Time difference indicates recent reboot

        Args:
            running_alpine_vmi: Running Alpine VM fixture
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing boot time change for VMI: {vm.name}")

        boot_time_before = get_boot_time_from_vm(vm=vm)
        LOGGER.info(f"Boot time before reset: {boot_time_before}")

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        boot_time_after = get_boot_time_from_vm(vm=vm)
        LOGGER.info(f"Boot time after reset: {boot_time_after}")

        assert boot_time_before != boot_time_after, (
            f"Boot time should change after reset, indicating guest reboot. "
            f"Before: {boot_time_before}, After: {boot_time_after}"
        )

        LOGGER.info("Boot time change test completed successfully")


class TestVMIResetAPIErrorHandling:
    """
    Tests for VMI reset API error handling.

    Preconditions:
        - CNV deployment with reset subresource support
    """

    @pytest.mark.polarion("VIRTSTRAT-357-05")
    def test_reset_fails_on_stopped_vmi(self, stopped_vmi: VirtualMachineForTests) -> None:
        """
        [NEGATIVE] Test that reset fails appropriately on a stopped VMI.

        Related: TS-05, AC-6, KL-01

        Preconditions:
            - VirtualMachineInstance exists in Stopped state

        Steps:
            1. Issue PUT request to /virtualmachineinstances/{name}/reset

        Expected:
            - Reset API call fails with appropriate HTTP error code (4xx)
            - Error message indicates VMI is not running

        Args:
            stopped_vmi: Stopped VM fixture
        """
        vm = stopped_vmi
        LOGGER.info(f"Testing reset failure on stopped VMI: {vm.name}")

        with pytest.raises(Exception) as exc_info:
            vm.vmi.reset()

        LOGGER.info(f"Reset on stopped VMI raised exception as expected: {exc_info.value}")

        error_message = str(exc_info.value).lower()
        assert any(
            keyword in error_message
            for keyword in ["not running", "stopped", "invalid", "cannot"]
        ), f"Error message should indicate VMI is not running. Got: {exc_info.value}"

        LOGGER.info("Reset failure on stopped VMI test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-06")
    def test_reset_fails_on_nonexistent_vmi(
        self, unprivileged_client, namespace
    ) -> None:
        """
        [NEGATIVE] Test that reset fails gracefully on non-existent VMI.

        Related: TS-06, AC-6

        Steps:
            1. Issue PUT request to /virtualmachineinstances/nonexistent-vmi/reset

        Expected:
            - Reset API call fails with HTTP 404
            - Error message indicates VMI not found

        Args:
            unprivileged_client: Unprivileged Kubernetes client
            namespace: Test namespace
        """
        from ocp_resources.virtual_machine_instance import VirtualMachineInstance

        nonexistent_vmi_name = "nonexistent-vmi-reset-test"
        LOGGER.info(f"Testing reset failure on non-existent VMI: {nonexistent_vmi_name}")

        vmi = VirtualMachineInstance(
            name=nonexistent_vmi_name,
            namespace=namespace.name,
            client=unprivileged_client,
        )

        with pytest.raises(Exception) as exc_info:
            vmi.reset()

        LOGGER.info(f"Reset on non-existent VMI raised exception as expected: {exc_info.value}")

        error_message = str(exc_info.value).lower()
        assert any(
            keyword in error_message for keyword in ["not found", "404", "does not exist"]
        ), f"Error message should indicate VMI not found. Got: {exc_info.value}"

        LOGGER.info("Reset failure on non-existent VMI test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-07")
    def test_reset_on_paused_vmi(self, paused_vmi: VirtualMachineForTests) -> None:
        """
        [NEGATIVE] Test reset behavior on a paused VMI.

        Related: TS-12, AC-6, KL-01

        Preconditions:
            - Running VirtualMachineInstance
            - VMI is paused via pause subresource

        Steps:
            1. Issue PUT request to /virtualmachineinstances/{name}/reset

        Expected:
            - Reset API call fails with appropriate HTTP error code
            - Error message indicates VMI is paused

        Args:
            paused_vmi: Paused VM fixture
        """
        vm = paused_vmi
        LOGGER.info(f"Testing reset failure on paused VMI: {vm.name}")

        with pytest.raises(Exception) as exc_info:
            vm.vmi.reset()

        LOGGER.info(f"Reset on paused VMI raised exception as expected: {exc_info.value}")

        error_message = str(exc_info.value).lower()
        assert any(
            keyword in error_message for keyword in ["paused", "invalid", "cannot"]
        ), f"Error message should indicate VMI is paused. Got: {exc_info.value}"

        LOGGER.info("Reset failure on paused VMI test completed successfully")
