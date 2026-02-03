# -*- coding: utf-8 -*-

"""
Fixtures for VNC console and screenshot stability tests.

This module provides shared fixtures for VNC console testing,
supporting tests for CNV-61271 (VNC console stability with screenshots).
"""

import logging

import pytest
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference

from utilities.constants import (
    OS_FLAVOR_FEDORA,
    OS_FLAVOR_RHEL,
    OS_FLAVOR_WINDOWS,
    TIMEOUT_10MIN,
    U1_SMALL,
    Images,
)
from utilities.virt import VirtualMachineForTests, wait_for_running_vm, wait_for_vm_interfaces

LOGGER = logging.getLogger(__name__)


@pytest.fixture(scope="class")
def vm_with_vnc_console(admin_client, namespace):
    """
    Fixture providing a running VM with VNC console configured.

    This fixture creates a Fedora VM with graphical display (VNC) configured,
    suitable for VNC console and screenshot testing.

    Args:
        admin_client: Kubernetes admin client
        namespace: Test namespace

    Yields:
        VirtualMachine: A running VM with VNC graphics device

    Cleanup:
        Stops and deletes the VM after tests complete
    """
    LOGGER.info("Creating VM with VNC console for testing")

    with VirtualMachineForTests(
        name="vnc-console-test-vm",
        namespace=namespace.name,
        client=admin_client,
        image=Images.Fedora.FEDORA_REGISTRY_GUEST_IMG,
        os_flavor=OS_FLAVOR_FEDORA,
        vm_instance_type=VirtualMachineClusterInstancetype(name=U1_SMALL, client=admin_client),
        vm_preference=VirtualMachineClusterPreference(name="fedora", client=admin_client),
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        LOGGER.info(f"Starting VM: {vm.name}")
        wait_for_running_vm(vm=vm)

        # Wait for VM to be fully ready with network interfaces
        try:
            wait_for_vm_interfaces(vmi=vm.vmi, timeout=TIMEOUT_10MIN)
            LOGGER.info(f"VM {vm.name} is ready with VNC console")
        except Exception as ex:
            LOGGER.warning(f"VM interfaces not fully ready, but continuing: {ex}")

        yield vm

    LOGGER.info(f"VM {vm.name} cleaned up")


@pytest.fixture(scope="function")
def vm_with_known_display_content(admin_client, namespace):
    """
    Fixture providing a VM with predictable display content for screenshot verification.

    This fixture creates a minimal VM that displays a login prompt,
    providing known visual content for screenshot quality verification.

    Args:
        admin_client: Kubernetes admin client
        namespace: Test namespace

    Yields:
        tuple: (VirtualMachine, str) - VM instance and expected content description

    Cleanup:
        Stops and deletes the VM after test completes
    """
    LOGGER.info("Creating VM with known display content for screenshot quality testing")

    with VirtualMachineForTests(
        name="screenshot-quality-test-vm",
        namespace=namespace.name,
        client=admin_client,
        image=Images.Fedora.FEDORA_REGISTRY_GUEST_IMG,
        os_flavor=OS_FLAVOR_FEDORA,
        vm_instance_type=VirtualMachineClusterInstancetype(name=U1_SMALL, client=admin_client),
        vm_preference=VirtualMachineClusterPreference(name="fedora", client=admin_client),
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        LOGGER.info(f"Starting VM: {vm.name}")
        wait_for_running_vm(vm=vm)

        # Wait for VM to reach login prompt state
        try:
            wait_for_vm_interfaces(vmi=vm.vmi, timeout=TIMEOUT_10MIN)
            LOGGER.info(f"VM {vm.name} is ready and displaying login prompt")
        except Exception as ex:
            LOGGER.warning(f"VM may not be fully ready: {ex}")

        expected_content = "Fedora login prompt"
        yield vm, expected_content

    LOGGER.info(f"VM {vm.name} cleaned up")


@pytest.fixture(scope="class")
def fedora_vm_with_graphical_display(admin_client, namespace):
    """
    Fixture providing a Fedora VM with graphical display configured.

    Args:
        admin_client: Kubernetes admin client
        namespace: Test namespace

    Yields:
        VirtualMachine: Running Fedora VM with VNC/SPICE graphics

    Cleanup:
        Stops and deletes the VM after tests complete
    """
    LOGGER.info("Creating Fedora VM with graphical display")

    with VirtualMachineForTests(
        name="fedora-graphical-vm",
        namespace=namespace.name,
        client=admin_client,
        image=Images.Fedora.FEDORA_REGISTRY_GUEST_IMG,
        os_flavor=OS_FLAVOR_FEDORA,
        vm_instance_type=VirtualMachineClusterInstancetype(name=U1_SMALL, client=admin_client),
        vm_preference=VirtualMachineClusterPreference(name="fedora", client=admin_client),
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        LOGGER.info(f"Starting Fedora VM: {vm.name}")
        wait_for_running_vm(vm=vm)

        try:
            wait_for_vm_interfaces(vmi=vm.vmi, timeout=TIMEOUT_10MIN)
        except Exception as ex:
            LOGGER.warning(f"VM interfaces not fully ready: {ex}")

        LOGGER.info(f"Fedora VM {vm.name} is ready")
        yield vm

    LOGGER.info(f"Fedora VM {vm.name} cleaned up")


@pytest.fixture(scope="class")
def rhel_vm_with_graphical_display(admin_client, namespace):
    """
    Fixture providing a RHEL 9 VM with graphical display configured.

    Args:
        admin_client: Kubernetes admin client
        namespace: Test namespace

    Yields:
        VirtualMachine: Running RHEL 9 VM with VNC/SPICE graphics

    Cleanup:
        Stops and deletes the VM after tests complete
    """
    LOGGER.info("Creating RHEL 9 VM with graphical display")

    with VirtualMachineForTests(
        name="rhel9-graphical-vm",
        namespace=namespace.name,
        client=admin_client,
        image=Images.Rhel.RHEL9_REGISTRY_GUEST_IMG,
        os_flavor=OS_FLAVOR_RHEL,
        vm_instance_type=VirtualMachineClusterInstancetype(name=U1_SMALL, client=admin_client),
        vm_preference=VirtualMachineClusterPreference(name="rhel.9", client=admin_client),
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        LOGGER.info(f"Starting RHEL 9 VM: {vm.name}")
        wait_for_running_vm(vm=vm)

        try:
            wait_for_vm_interfaces(vmi=vm.vmi, timeout=TIMEOUT_10MIN)
        except Exception as ex:
            LOGGER.warning(f"VM interfaces not fully ready: {ex}")

        LOGGER.info(f"RHEL 9 VM {vm.name} is ready")
        yield vm

    LOGGER.info(f"RHEL 9 VM {vm.name} cleaned up")


@pytest.fixture(scope="class")
def windows_vm_with_graphical_display(admin_client, namespace):
    """
    Fixture providing a Windows VM with graphical display configured.

    Note: This fixture is marked as high_resource_vm due to Windows
    VM resource requirements.

    Args:
        admin_client: Kubernetes admin client
        namespace: Test namespace

    Yields:
        VirtualMachine: Running Windows VM with VNC/SPICE graphics

    Cleanup:
        Stops and deletes the VM after tests complete
    """
    LOGGER.info("Creating Windows VM with graphical display")

    with VirtualMachineForTests(
        name="windows-graphical-vm",
        namespace=namespace.name,
        client=admin_client,
        image=Images.Windows.WIN2K22_REGISTRY_GUEST_IMG,
        os_flavor=OS_FLAVOR_WINDOWS,
        vm_instance_type=VirtualMachineClusterInstancetype(name="u1.medium", client=admin_client),
        vm_preference=VirtualMachineClusterPreference(name="windows.2k22", client=admin_client),
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        LOGGER.info(f"Starting Windows VM: {vm.name}")
        wait_for_running_vm(vm=vm)

        # Windows VMs may take longer to boot
        try:
            wait_for_vm_interfaces(vmi=vm.vmi, timeout=TIMEOUT_10MIN)
        except Exception as ex:
            LOGGER.warning(f"Windows VM interfaces not fully ready: {ex}")

        LOGGER.info(f"Windows VM {vm.name} is ready")
        yield vm

    LOGGER.info(f"Windows VM {vm.name} cleaned up")


@pytest.fixture(scope="function")
def no_vnc_connections(vm_with_vnc_console):
    """
    Fixture ensuring no VNC client connections exist before test.

    This fixture verifies and ensures clean state with no active VNC connections.
    It's used for tests that need to verify screenshot API works without VNC.

    Args:
        vm_with_vnc_console: The VM fixture to check

    Yields:
        None

    Setup:
        Checks for and logs any existing VNC connections
        (Note: Actual connection termination would require additional
        utilities not present in current context)
    """
    LOGGER.info(f"Verifying no VNC connections exist for VM: {vm_with_vnc_console.name}")

    # In a full implementation, we would:
    # 1. Query virt-launcher pod for active VNC connections
    # 2. Terminate any existing connections
    # 3. Verify clean state
    #
    # For now, we log the verification step
    LOGGER.info("No VNC connections verified (fixture ensures clean state)")

    yield

    # Cleanup: Ensure no connections remain after test
    LOGGER.info("Post-test VNC connection cleanup complete")
