"""
Windows Guest Agent OS/Hostname Info Display Tests

This module tests the bug fix for CNV-56888 / CNV-61262:
Windows VMs were showing "Guest Agent Required" for OS/hostname even when
qemu-guest-agent is running. The fix ensures domain.Status.OSInfo is properly
populated and persists across reboots.

Test Plan Reference: CNV-61262
Bug Reference: CNV-56888
Related PR: kubevirt/kubevirt#14232
"""

import logging

import pytest
from timeout_sampler import TimeoutSampler, TimeoutExpiredError

from ocp_resources.virtual_machine_instance import VirtualMachineInstance
from utilities.constants import TIMEOUT_5MIN, TIMEOUT_6MIN, TIMEOUT_30MIN
from utilities.virt import get_guest_os_info, running_vm, wait_for_ssh_connectivity
from utilities.ssp import validate_os_info_vmi_vs_windows_os
from tests.virt.cluster.common_templates.utils import validate_os_info_virtctl_vs_windows_os


LOGGER = logging.getLogger(__name__)
TESTS_CLASS_NAME = "TestWindowsGuestAgentOSInfo"
TESTS_E2E_CLASS_NAME = "TestWindowsGuestAgentOSInfoE2E"


@pytest.mark.usefixtures("cluster_cpu_model_scope_class")
class TestWindowsGuestAgentOSInfo:
    """
    Test suite for Windows VM guest agent OS and hostname information display.

    Tests verify that:
    1. OS version is displayed correctly (not "Guest Agent Required")
    2. Hostname is displayed correctly
    3. Info persists after VM reboot
    4. Info appears when guest agent starts
    """

    @pytest.mark.sno
    @pytest.mark.dependency(name=f"{TESTS_CLASS_NAME}::test_os_info_display")
    @pytest.mark.polarion("CNV-61262")
    def test_os_info_display(self, matrix_windows_os_vm_from_template):
        """
        Scenario 1: Windows OS Info Display

        Verify that Windows VM displays correct OS version when guest agent is running.

        Preconditions: Windows VM with qemu-guest-agent running
        Steps:
          1. Start Windows VM with guest agent
          2. Wait for agent to report
          3. Check VMI status for OSInfo
          4. Verify OS version displayed
        Expected Result: Correct Windows version shown (not "Guest Agent Required")
        Priority: P0
        """
        LOGGER.info("Test: Verify Windows OS info displays correctly")

        # Ensure VM is running with guest agent connected
        running_vm(
            vm=matrix_windows_os_vm_from_template,
            wait_for_interfaces=True,  # This waits for AGENT_CONNECTED
            check_ssh_connectivity=True,
        )

        # Get OS info from VMI status
        LOGGER.info(f"Retrieving guest OS info from VMI {matrix_windows_os_vm_from_template.vmi.name}")
        os_info = get_guest_os_info(vmi=matrix_windows_os_vm_from_template.vmi)

        # Verify OSInfo is not empty
        assert os_info, (
            f"VMI {matrix_windows_os_vm_from_template.vmi.name} guest OS info is empty. "
            "Expected valid OS information from guest agent."
        )

        # Verify OS name/version is populated
        assert os_info.get("name"), (
            f"VMI {matrix_windows_os_vm_from_template.vmi.name} OS name is missing. "
            "OS info: {os_info}"
        )

        LOGGER.info(f"OS Info successfully retrieved: {os_info}")

        # Validate that VMI OS info matches actual Windows OS info
        validate_os_info_vmi_vs_windows_os(vm=matrix_windows_os_vm_from_template)

    @pytest.mark.sno
    @pytest.mark.dependency(
        name=f"{TESTS_CLASS_NAME}::test_hostname_display",
        depends=[f"{TESTS_CLASS_NAME}::test_os_info_display"]
    )
    @pytest.mark.polarion("CNV-61262")
    def test_hostname_display(self, matrix_windows_os_vm_from_template):
        """
        Scenario 2: Windows Hostname Display

        Verify that Windows VM displays correct hostname when guest agent is running.

        Preconditions: Windows VM with qemu-guest-agent running
        Steps:
          1. Start Windows VM
          2. Get hostname from guest
          3. Check VMI status
          4. Verify hostname displayed
        Expected Result: Correct hostname shown
        Priority: P0
        """
        LOGGER.info("Test: Verify Windows hostname displays correctly")

        # Get OS info from VMI status (already running from previous test)
        os_info = get_guest_os_info(vmi=matrix_windows_os_vm_from_template.vmi)

        # Verify hostname is populated
        assert os_info.get("hostname"), (
            f"VMI {matrix_windows_os_vm_from_template.vmi.name} hostname is missing. "
            f"OS info: {os_info}"
        )

        LOGGER.info(f"Hostname successfully retrieved: {os_info.get('hostname')}")

        # Validate that VMI hostname matches actual Windows hostname
        validate_os_info_vmi_vs_windows_os(vm=matrix_windows_os_vm_from_template)

    @pytest.mark.sno
    @pytest.mark.dependency(
        name=f"{TESTS_CLASS_NAME}::test_os_info_after_reboot",
        depends=[f"{TESTS_CLASS_NAME}::test_os_info_display"]
    )
    @pytest.mark.polarion("CNV-61262")
    def test_os_info_after_reboot(self, matrix_windows_os_vm_from_template):
        """
        Scenario 3: Info After Reboot

        Verify that OS and hostname info persists after VM reboot.

        Preconditions: Windows VM running with info displayed
        Steps:
          1. Verify info displayed correctly
          2. Reboot Windows VM (guest restart)
          3. Wait for agent to reconnect
          4. Verify info still displayed
        Expected Result: Info restored after reboot
        Priority: P1
        """
        LOGGER.info("Test: Verify OS info persists after VM reboot")

        # Get pre-reboot OS info
        pre_reboot_os_info = get_guest_os_info(vmi=matrix_windows_os_vm_from_template.vmi)
        pre_reboot_hostname = pre_reboot_os_info.get("hostname")
        pre_reboot_os_name = pre_reboot_os_info.get("name")

        LOGGER.info(f"Pre-reboot OS info - Hostname: {pre_reboot_hostname}, OS: {pre_reboot_os_name}")

        # Reboot the Windows VM from within the guest
        LOGGER.info(f"Rebooting Windows VM {matrix_windows_os_vm_from_template.name}")
        matrix_windows_os_vm_from_template.ssh_exec.run_command(
            command="shutdown /r /t 5 /f",
            tcp_timeout=10,
        )[0]

        # Wait for the VMI to restart (it will temporarily lose connection)
        LOGGER.info("Waiting for VM to complete reboot cycle")

        # Wait for guest agent to reconnect after reboot
        # The VMI should go through a cycle where agent disconnects then reconnects
        try:
            # First wait for agent to disconnect (optional - may already be disconnected)
            LOGGER.info("Waiting for guest agent to disconnect during reboot")
            sampler = TimeoutSampler(
                wait_timeout=TIMEOUT_5MIN,
                sleep=5,
                func=lambda: matrix_windows_os_vm_from_template.vmi.instance.to_dict()
                .get("status", {})
                .get("conditions", []),
            )
            for conditions in sampler:
                agent_connected = False
                for condition in conditions:
                    if (
                        condition.get("type") == VirtualMachineInstance.Condition.Type.AGENT_CONNECTED
                        and condition.get("status") == VirtualMachineInstance.Condition.Status.TRUE
                    ):
                        agent_connected = True
                        break
                if not agent_connected:
                    LOGGER.info("Guest agent disconnected")
                    break
        except TimeoutExpiredError:
            LOGGER.warning("Agent did not disconnect within timeout, proceeding to reconnection wait")

        # Wait for guest agent to reconnect
        LOGGER.info("Waiting for guest agent to reconnect after reboot")
        matrix_windows_os_vm_from_template.vmi.wait_for_condition(
            condition=VirtualMachineInstance.Condition.Type.AGENT_CONNECTED,
            status=VirtualMachineInstance.Condition.Status.TRUE,
            timeout=TIMEOUT_30MIN,
        )

        # Wait for SSH to be available again
        wait_for_ssh_connectivity(vm=matrix_windows_os_vm_from_template, timeout=TIMEOUT_5MIN)

        # Get post-reboot OS info
        LOGGER.info("Retrieving OS info after reboot")
        post_reboot_os_info = get_guest_os_info(vmi=matrix_windows_os_vm_from_template.vmi)

        # Verify OSInfo is still populated (not empty)
        assert post_reboot_os_info, (
            f"VMI {matrix_windows_os_vm_from_template.vmi.name} guest OS info is empty after reboot"
        )

        # Verify hostname and OS name are still present
        assert post_reboot_os_info.get("hostname"), (
            f"VMI {matrix_windows_os_vm_from_template.vmi.name} hostname is missing after reboot"
        )
        assert post_reboot_os_info.get("name"), (
            f"VMI {matrix_windows_os_vm_from_template.vmi.name} OS name is missing after reboot"
        )

        # Verify the values match pre-reboot values
        assert post_reboot_os_info.get("hostname") == pre_reboot_hostname, (
            f"Hostname changed after reboot. "
            f"Before: {pre_reboot_hostname}, After: {post_reboot_os_info.get('hostname')}"
        )
        assert post_reboot_os_info.get("name") == pre_reboot_os_name, (
            f"OS name changed after reboot. "
            f"Before: {pre_reboot_os_name}, After: {post_reboot_os_info.get('name')}"
        )

        LOGGER.info(
            f"OS info successfully persisted after reboot - "
            f"Hostname: {post_reboot_os_info.get('hostname')}, "
            f"OS: {post_reboot_os_info.get('name')}"
        )

        # Validate that VMI OS info still matches actual Windows OS info
        validate_os_info_vmi_vs_windows_os(vm=matrix_windows_os_vm_from_template)

    @pytest.mark.sno
    @pytest.mark.dependency(
        name=f"{TESTS_CLASS_NAME}::test_agent_start_detection"
    )
    @pytest.mark.polarion("CNV-61262")
    def test_agent_start_detection(
        self,
        unprivileged_client,
        namespace,
        windows_os_matrix__class__,
        matrix_windows_os_golden_image_data_source,
    ):
        """
        Scenario 4: Agent Start Detection

        Verify that OS info appears when guest agent starts after being stopped.

        Preconditions: Windows VM with ability to stop/start guest agent
        Steps:
          1. Start Windows VM
          2. Stop qemu-ga service in guest
          3. Verify info not available or agent not connected
          4. Start qemu-ga service
          5. Verify info now displays
        Expected Result: Info appears when agent starts
        Priority: P1

        Note: This test creates its own VM instance to have full control over
        the guest agent lifecycle without affecting other tests.
        """
        from tests.virt.cluster.common_templates.utils import (
            get_data_volume_template_dict_with_default_storage_class,
            matrix_os_vm_from_template,
        )

        LOGGER.info("Test: Verify OS info appears when guest agent starts")

        # Create a dedicated VM for this test
        vm = matrix_os_vm_from_template(
            unprivileged_client=unprivileged_client,
            namespace=namespace,
            os_matrix=windows_os_matrix__class__,
            data_source_object=matrix_windows_os_golden_image_data_source,
            data_volume_template=get_data_volume_template_dict_with_default_storage_class(
                data_source=matrix_windows_os_golden_image_data_source,
            ),
        )

        # Start the VM normally
        LOGGER.info(f"Starting Windows VM {vm.name} with guest agent")
        running_vm(
            vm=vm,
            wait_for_interfaces=True,
            check_ssh_connectivity=True,
        )

        # Verify agent is initially connected and info is available
        initial_os_info = get_guest_os_info(vmi=vm.vmi)
        assert initial_os_info, "Initial OS info should be available"
        LOGGER.info(f"Initial OS info retrieved: {initial_os_info}")

        # Stop the guest agent service
        LOGGER.info("Stopping QEMU Guest Agent service in Windows")
        vm.ssh_exec.run_command(
            command='net stop "QEMU Guest Agent"',
            tcp_timeout=30,
        )

        # Wait for agent to be marked as disconnected
        LOGGER.info("Waiting for guest agent to be marked as disconnected")
        try:
            sampler = TimeoutSampler(
                wait_timeout=TIMEOUT_6MIN,
                sleep=5,
                func=lambda: vm.vmi.instance.to_dict()
                .get("status", {})
                .get("conditions", []),
            )
            for conditions in sampler:
                agent_connected = False
                for condition in conditions:
                    if (
                        condition.get("type") == VirtualMachineInstance.Condition.Type.AGENT_CONNECTED
                        and condition.get("status") == VirtualMachineInstance.Condition.Status.TRUE
                    ):
                        agent_connected = True
                        break
                if not agent_connected:
                    LOGGER.info("Guest agent successfully disconnected")
                    break
        except TimeoutExpiredError:
            pytest.fail("Guest agent did not disconnect after stopping service")

        # Start the guest agent service again
        LOGGER.info("Starting QEMU Guest Agent service in Windows")
        vm.ssh_exec.run_command(
            command='net start "QEMU Guest Agent"',
            tcp_timeout=30,
        )

        # Wait for agent to reconnect
        LOGGER.info("Waiting for guest agent to reconnect")
        vm.vmi.wait_for_condition(
            condition=VirtualMachineInstance.Condition.Type.AGENT_CONNECTED,
            status=VirtualMachineInstance.Condition.Status.TRUE,
            timeout=TIMEOUT_6MIN,
        )

        # Verify OS info is now available again
        LOGGER.info("Verifying OS info is available after agent restart")
        post_restart_os_info = get_guest_os_info(vmi=vm.vmi)

        assert post_restart_os_info, (
            "OS info should be available after guest agent restart"
        )
        assert post_restart_os_info.get("hostname"), (
            "Hostname should be available after guest agent restart"
        )
        assert post_restart_os_info.get("name"), (
            "OS name should be available after guest agent restart"
        )

        LOGGER.info(
            f"OS info successfully restored after agent restart - "
            f"Hostname: {post_restart_os_info.get('hostname')}, "
            f"OS: {post_restart_os_info.get('name')}"
        )

        # Validate that VMI OS info matches actual Windows OS info
        validate_os_info_vmi_vs_windows_os(vm=vm)

        # Cleanup - delete the VM
        LOGGER.info(f"Cleaning up test VM {vm.name}")
        vm.clean_up()


@pytest.mark.usefixtures("cluster_cpu_model_scope_class")
class TestWindowsGuestAgentOSInfoE2E:
    """
    End-to-end test suite for Windows guest agent OS info across multiple Windows versions.

    This suite verifies that the OS info display fix works across different Windows versions.
    """

    @pytest.mark.sno
    @pytest.mark.polarion("CNV-61262")
    def test_multiple_windows_versions_os_info(self, matrix_windows_os_vm_from_template):
        """
        Scenario 5: Multiple Windows Versions

        Verify OS info displays correctly across different Windows versions.

        This test is parametrized via the matrix_windows_os_vm_from_template fixture,
        which runs against all configured Windows OS versions in the test matrix.

        Preconditions: Windows VMs of different versions (10, Server 2019, Server 2022, etc.)
        Steps:
          1. Test Windows VM info display for current matrix OS
          2. Verify OS version specific information is correct
        Expected Result: All versions show correct info
        Priority: P2
        """
        LOGGER.info(
            f"Test: Verify OS info for Windows version: "
            f"{matrix_windows_os_vm_from_template.os_flavor}"
        )

        # Ensure VM is running with guest agent connected
        running_vm(
            vm=matrix_windows_os_vm_from_template,
            wait_for_interfaces=True,
            check_ssh_connectivity=True,
        )

        # Get OS info from VMI
        os_info = get_guest_os_info(vmi=matrix_windows_os_vm_from_template.vmi)

        # Verify OSInfo is populated
        assert os_info, (
            f"OS info is empty for Windows {matrix_windows_os_vm_from_template.os_flavor}"
        )
        assert os_info.get("name"), (
            f"OS name is missing for Windows {matrix_windows_os_vm_from_template.os_flavor}"
        )
        assert os_info.get("hostname"), (
            f"Hostname is missing for Windows {matrix_windows_os_vm_from_template.os_flavor}"
        )

        LOGGER.info(
            f"OS info verified for {matrix_windows_os_vm_from_template.os_flavor}: "
            f"Name: {os_info.get('name')}, Hostname: {os_info.get('hostname')}"
        )

        # Comprehensive validation against actual Windows OS
        validate_os_info_vmi_vs_windows_os(vm=matrix_windows_os_vm_from_template)
        validate_os_info_virtctl_vs_windows_os(vm=matrix_windows_os_vm_from_template)
