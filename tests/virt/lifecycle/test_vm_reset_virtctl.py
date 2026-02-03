# -*- coding: utf-8 -*-

"""
VirtualMachineInstance Reset via virtctl Tests

STP Reference: https://issues.redhat.com/browse/VIRTSTRAT-357

This module contains tests for the 'virtctl reset' command functionality,
validating the CLI user experience and proper integration with the reset
subresource API.
"""

import logging

import pytest
from utilities.virt import VirtualMachineForTests, wait_for_ssh_connectivity

from tests.virt.lifecycle.conftest import get_boot_time_from_vm
from utilities.constants import TIMEOUT_5MIN
from utilities.infra import run_virtctl_command

pytestmark = pytest.mark.gating

LOGGER = logging.getLogger(__name__)


class TestVirtctlReset:
    """
    Tests for VMI reset via virtctl command.

    Preconditions:
        - virtctl binary includes reset command
        - CNV deployment with reset subresource support
        - Running VirtualMachineInstance with Fedora
        - VMI is SSH accessible
    """

    @pytest.mark.polarion("VIRTSTRAT-357-08")
    def test_virtctl_reset_running_vmi(self, running_alpine_vmi: VirtualMachineForTests) -> None:
        """
        Test that 'virtctl reset' command successfully resets a running VMI.

        Related: TS-02, AC-1, AC-4

        Steps:
            1. Record current boot time from the running VMI
            2. Execute 'virtctl reset <vmi-name>' command
            3. Wait for command completion
            4. Wait for VMI to become accessible
            5. Record new boot time from the VMI

        Expected:
            - virtctl reset command exits with code 0
            - Command output confirms reset initiated
            - Boot time is different (guest rebooted)
            - VMI is SSH accessible after reset

        Args:
            running_alpine_vmi: Running Alpine VM fixture
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing virtctl reset on VMI: {vm.vmi.name}")

        boot_time_before = get_boot_time_from_vm(vm=vm)
        LOGGER.info(f"Boot time before reset: {boot_time_before}")

        LOGGER.info(f"Executing: virtctl reset {vm.vmi.name}")
        result = run_virtctl_command(
            command=f"reset {vm.vmi.name}",
            namespace=vm.namespace,
        )

        assert result[0] == 0, f"virtctl reset command should exit with code 0. Got: {result[0]}"

        command_output = result[1].lower()
        LOGGER.info(f"virtctl reset output: {result[1]}")

        assert any(
            keyword in command_output for keyword in ["reset", "success", "initiated"]
        ), f"Command output should confirm reset initiated. Got: {result[1]}"

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        boot_time_after = get_boot_time_from_vm(vm=vm)
        LOGGER.info(f"Boot time after reset: {boot_time_after}")

        assert boot_time_before != boot_time_after, (
            f"Boot time should change after reset. "
            f"Before: {boot_time_before}, After: {boot_time_after}"
        )

        assert vm.ssh_exec.executor().is_connective(), (  # type: ignore[attr-defined]
            f"VMI should be SSH accessible after reset"
        )

        LOGGER.info("virtctl reset test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-09")
    def test_virtctl_reset_with_namespace_flag(
        self, running_alpine_vmi: VirtualMachineForTests
    ) -> None:
        """
        Test that 'virtctl reset' works with --namespace flag.

        Related: AC-4

        Preconditions:
            - VirtualMachineInstance running in custom namespace

        Steps:
            1. Execute 'virtctl reset <vmi-name> --namespace <custom-ns>' command
            2. Wait for command completion

        Expected:
            - virtctl reset command exits with code 0
            - VMI in custom namespace is reset successfully

        Args:
            running_alpine_vmi: Running Alpine VM fixture
        """
        vm = running_alpine_vmi
        LOGGER.info(f"Testing virtctl reset with --namespace flag for VMI: {vm.vmi.name}")

        LOGGER.info(f"Executing: virtctl reset {vm.vmi.name} --namespace {vm.namespace}")
        result = run_virtctl_command(
            command=f"reset {vm.vmi.name} --namespace {vm.namespace}",
        )

        assert result[0] == 0, (
            f"virtctl reset command with --namespace should exit with code 0. Got: {result[0]}"
        )

        LOGGER.info(f"virtctl reset output: {result[1]}")

        LOGGER.info("Waiting for VMI to become accessible after reset")
        vm.vmi.wait_until_running()
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)

        assert vm.ssh_exec.executor().is_connective(), (  # type: ignore[attr-defined]
            f"VMI should be SSH accessible after reset"
        )

        LOGGER.info("virtctl reset with --namespace flag test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-10")
    def test_virtctl_reset_nonexistent_vmi(self, namespace) -> None:
        """
        [NEGATIVE] Test that 'virtctl reset' fails gracefully on non-existent VMI.

        Related: TS-06, AC-6

        Steps:
            1. Execute 'virtctl reset nonexistent-vmi' command

        Expected:
            - virtctl reset command exits with non-zero code
            - Error message indicates VMI not found

        Args:
            namespace: Test namespace
        """
        nonexistent_vmi_name = "nonexistent-vmi-virtctl-test"
        LOGGER.info(f"Testing virtctl reset failure on non-existent VMI: {nonexistent_vmi_name}")

        LOGGER.info(f"Executing: virtctl reset {nonexistent_vmi_name}")
        result = run_virtctl_command(
            command=f"reset {nonexistent_vmi_name}",
            namespace=namespace.name,
            check=False,
        )

        assert result[0] != 0, (
            f"virtctl reset on non-existent VMI should exit with non-zero code. Got: {result[0]}"
        )

        error_output = result[1].lower()
        LOGGER.info(f"virtctl reset error output: {result[1]}")

        assert any(
            keyword in error_output for keyword in ["not found", "does not exist", "error"]
        ), f"Error message should indicate VMI not found. Got: {result[1]}"

        LOGGER.info("virtctl reset failure on non-existent VMI test completed successfully")

    @pytest.mark.polarion("VIRTSTRAT-357-11")
    def test_virtctl_reset_stopped_vmi(self, stopped_vmi: VirtualMachineForTests) -> None:
        """
        [NEGATIVE] Test that 'virtctl reset' fails appropriately on stopped VMI.

        Related: TS-05, AC-6

        Preconditions:
            - VirtualMachineInstance exists in Stopped state

        Steps:
            1. Execute 'virtctl reset <vmi-name>' command

        Expected:
            - virtctl reset command exits with non-zero code
            - Error message indicates VMI is not running

        Args:
            stopped_vmi: Stopped VM fixture
        """
        vm = stopped_vmi
        LOGGER.info(f"Testing virtctl reset failure on stopped VMI: {vm.name}")

        LOGGER.info(f"Executing: virtctl reset {vm.name}")
        result = run_virtctl_command(
            command=f"reset {vm.name}",
            namespace=vm.namespace,
            check=False,
        )

        assert result[0] != 0, (
            f"virtctl reset on stopped VMI should exit with non-zero code. Got: {result[0]}"
        )

        error_output = result[1].lower()
        LOGGER.info(f"virtctl reset error output: {result[1]}")

        assert any(
            keyword in error_output
            for keyword in ["not running", "stopped", "invalid", "error"]
        ), f"Error message should indicate VMI is not running. Got: {result[1]}"

        LOGGER.info("virtctl reset failure on stopped VMI test completed successfully")
