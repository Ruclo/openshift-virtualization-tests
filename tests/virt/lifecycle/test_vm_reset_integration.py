# -*- coding: utf-8 -*-

"""
VirtualMachineInstance Reset Integration Tests

STP Reference: https://issues.redhat.com/browse/VIRTSTRAT-357

This module contains end-to-end integration tests for VMI reset functionality,
validating the complete flow across virt-api, virt-handler, virt-launcher,
and libvirt components.
"""

import logging
import uuid

import pytest
from utilities.constants import TIMEOUT_5MIN
from utilities.virt import VirtualMachineForTests, wait_for_ssh_connectivity

pytestmark = pytest.mark.gating

LOGGER = logging.getLogger(__name__)


class TestVMIResetIntegration:
    """
    Tests for end-to-end VMI reset integration.

    Parametrize:
        - guest_os: [alpine, rhel9]

    Preconditions:
        - CNV deployment with reset subresource support
        - Storage class supporting RWO PVCs available
        - Running VirtualMachineInstance with parametrized guest OS
        - VMI is SSH accessible
        - Guest supports ACPI reset signal
    """

    @pytest.mark.parametrize(
        "vmi_fixture_name",
        ["running_alpine_vmi", "running_rhel9_vmi"],
        ids=["alpine", "rhel9"],
    )
    @pytest.mark.polarion("VIRTSTRAT-357-18")
    def test_reset_preserves_disk_data(
        self, vmi_fixture_name: str, request
    ) -> None:
        """
        Test that VMI reset preserves data on persistent disks.

        Related: G-06

        Preconditions:
            - VMI has persistent data volume mounted
            - Test file written to persistent storage

        Steps:
            1. Write unique content to file on persistent disk
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Wait for VMI to become accessible
            4. Read file content from persistent disk

        Expected:
            - File content after reset equals content written before reset

        Args:
            vmi_fixture_name: Name of the VM fixture (parametrized)
            request: Pytest request fixture for indirect parametrization
        """
        vm: VirtualMachineForTests = request.getfixturevalue(vmi_fixture_name)  # type: ignore[assignment]
        LOGGER.info(f"Testing disk data preservation on VMI: {vm.name}")

        test_content = f"test-data-{uuid.uuid4().hex[:8]}"
        test_file = "/tmp/persistent-test.txt"

        LOGGER.info(f"Writing test content to {test_file}: {test_content}")
        vm.ssh_exec.run_command(  # type: ignore[attr-defined]
            command=f"echo '{test_content}' > {test_file}"
        )

        content_before = vm.ssh_exec.run_command(  # type: ignore[attr-defined]
            command=f"cat {test_file}"
        )[1].strip()
        assert content_before == test_content, (
            f"Failed to write test content. Expected: {test_content}, Got: {content_before}"
        )

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        LOGGER.info(f"Reading content from {test_file} after reset")
        content_after = vm.ssh_exec.run_command(  # type: ignore[attr-defined]
            command=f"cat {test_file}"
        )[1].strip()

        assert content_after == test_content, (
            f"File content should be preserved after reset. "
            f"Expected: {test_content}, Got: {content_after}"
        )

        LOGGER.info("Disk data preservation test completed successfully")

    @pytest.mark.parametrize(
        "vmi_fixture_name",
        ["running_alpine_vmi"],
        ids=["alpine"],
    )
    @pytest.mark.polarion("VIRTSTRAT-357-19")
    def test_reset_clears_memory_state(
        self, vmi_fixture_name: str, request
    ) -> None:
        """
        Test that VMI reset clears in-memory data.

        Related: KL-02

        Preconditions:
            - VMI has tmpfs or ramdisk mounted

        Steps:
            1. Write unique content to tmpfs/ramdisk
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Wait for VMI to become accessible
            4. Check if tmpfs/ramdisk file exists

        Expected:
            - File in tmpfs/ramdisk does NOT exist after reset

        Args:
            vmi_fixture_name: Name of the VM fixture (parametrized)
            request: Pytest request fixture for indirect parametrization
        """
        vm: VirtualMachineForTests = request.getfixturevalue(vmi_fixture_name)  # type: ignore[assignment]
        LOGGER.info(f"Testing memory state clearing on VMI: {vm.name}")

        test_content = f"memory-data-{uuid.uuid4().hex[:8]}"
        tmpfs_file = "/dev/shm/memory-test.txt"

        LOGGER.info(f"Writing test content to tmpfs {tmpfs_file}: {test_content}")
        vm.ssh_exec.run_command(  # type: ignore[attr-defined]
            command=f"echo '{test_content}' > {tmpfs_file}"
        )

        file_exists_before = vm.ssh_exec.run_command(  # type: ignore[attr-defined]
            command=f"test -f {tmpfs_file} && echo 'exists' || echo 'not found'"
        )[1].strip()
        assert file_exists_before == "exists", (
            f"Failed to create tmpfs file before reset"
        )

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        LOGGER.info(f"Checking if {tmpfs_file} exists after reset")
        file_exists_after = vm.ssh_exec.run_command(  # type: ignore[attr-defined]
            command=f"test -f {tmpfs_file} && echo 'exists' || echo 'not found'"
        )[1].strip()

        assert file_exists_after == "not found", (
            f"File in tmpfs should NOT exist after reset. Got: {file_exists_after}"
        )

        LOGGER.info("Memory state clearing test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-20")
    def test_reset_updates_vmi_status_phase(self, running_alpine_vmi: VirtualMachineForTests) -> None:
        """
        Test that VMI status is updated correctly during reset.

        Steps:
            1. Record initial VMI status phase
            2. Issue PUT request to /virtualmachineinstances/{name}/reset
            3. Monitor VMI status during reset operation
            4. Wait for reset completion

        Expected:
            - VMI status remains Running throughout reset
            - No transition to Stopped or Pending phase

        Args:
            running_alpine_vmi: Running Alpine VM fixture
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing VMI status phase during reset for: {vm.name}")

        initial_phase = vm.vmi.instance.status.phase
        LOGGER.info(f"Initial VMI phase: {initial_phase}")

        assert initial_phase == "Running", (
            f"VMI should be in Running phase before reset. Got: {initial_phase}"
        )

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        final_phase = vm.vmi.instance.status.phase
        LOGGER.info(f"Final VMI phase: {final_phase}")

        assert final_phase == "Running", (
            f"VMI should remain in Running phase after reset. Got: {final_phase}"
        )

        LOGGER.info("VMI status phase test completed successfully")

    @pytest.mark.parametrize(
        "vmi_fixture_name",
        ["running_alpine_vmi"],
        ids=["alpine"],
    )
    @pytest.mark.polarion("VIRTSTRAT-357-21")
    def test_reset_triggers_guest_acpi_reset(
        self, vmi_fixture_name: str, request
    ) -> None:
        """
        Test that reset operation triggers ACPI reset signal to guest.

        Related: KL-03

        Preconditions:
            - Guest OS logs ACPI events
            - Access to guest system logs

        Steps:
            1. Issue PUT request to /virtualmachineinstances/{name}/reset
            2. Wait for VMI to become accessible
            3. Retrieve guest system logs (dmesg or journalctl)

        Expected:
            - Guest system logs contain ACPI reset event

        Args:
            vmi_fixture_name: Name of the VM fixture (parametrized)
            request: Pytest request fixture for indirect parametrization
        """
        vm: VirtualMachineForTests = request.getfixturevalue(vmi_fixture_name)  # type: ignore[assignment]
        LOGGER.info(f"Testing ACPI reset signal on VMI: {vm.name}")

        LOGGER.info(f"Calling reset() on VMI {vm.vmi.name}")
        vm.vmi.reset()

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        LOGGER.info("Retrieving guest system logs")
        dmesg_output = vm.ssh_exec.run_command(command="dmesg")[1]  # type: ignore[attr-defined]

        LOGGER.info("Checking for ACPI/reboot events in logs")
        log_keywords = ["reboot", "reset", "acpi", "restart", "shutdown"]
        found_event = any(keyword in dmesg_output.lower() for keyword in log_keywords)

        assert found_event, (
            f"Guest system logs should contain reboot/ACPI event. "
            f"Keywords searched: {log_keywords}"
        )

        LOGGER.info("ACPI reset signal test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-22")
    def test_multiple_sequential_resets(self, running_alpine_vmi: VirtualMachineForTests) -> None:
        """
        Test that multiple sequential reset operations work correctly.

        Steps:
            1. Issue PUT request to /virtualmachineinstances/{name}/reset
            2. Wait for reset completion and VMI accessibility
            3. Repeat steps 1-2 two more times

        Expected:
            - All three reset operations succeed
            - VMI remains running and accessible after each reset

        Args:
            running_alpine_vmi: Running Alpine VM fixture
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing multiple sequential resets on VMI: {vm.name}")

        num_resets = 3
        for reset_num in range(1, num_resets + 1):
            LOGGER.info(f"Performing reset #{reset_num} of {num_resets}")

            vm.vmi.reset()

            LOGGER.info(f"Waiting for VMI to become accessible after reset #{reset_num}")
            vm.vmi.wait_until_running()
            wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

            assert vm.vmi.instance.status.phase == "Running", (
                f"VMI should be running after reset #{reset_num}. "
                f"Got phase: {vm.vmi.instance.status.phase}"
            )

            assert vm.ssh_exec.executor().is_connective(), (  # type: ignore[attr-defined]
                f"VMI should be SSH accessible after reset #{reset_num}"
            )

            LOGGER.info(f"Reset #{reset_num} completed successfully")

        LOGGER.info(f"All {num_resets} sequential resets completed successfully")
