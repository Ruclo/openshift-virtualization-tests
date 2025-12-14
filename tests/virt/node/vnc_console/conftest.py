import logging

import pytest
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)

from utilities.constants import OS_FLAVOR_FEDORA, OS_FLAVOR_RHEL, OS_FLAVOR_WINDOWS, RHEL10_PREFERENCE, U1_SMALL, Images
from utilities.virt import VirtualMachineForTests, wait_for_running_vm

LOGGER = logging.getLogger(__name__)


@pytest.fixture(scope="class")
def running_fedora_vm(unprivileged_client, namespace):
    """
    Create and start a Fedora VM for VNC console testing.
    """
    with VirtualMachineForTests(
        name="fedora-vnc-test",
        image=Images.Fedora.FEDORA_CONTAINER_IMAGE,
        namespace=namespace.name,
        client=unprivileged_client,
        vm_instance_type=VirtualMachineClusterInstancetype(name=U1_SMALL, client=unprivileged_client),
        vm_preference=VirtualMachineClusterPreference(name=OS_FLAVOR_FEDORA, client=unprivileged_client),
        os_flavor=OS_FLAVOR_FEDORA,
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        wait_for_running_vm(vm=vm)
        yield vm


@pytest.fixture(scope="class")
def running_rhel_vm(unprivileged_client, namespace):
    """
    Create and start a RHEL VM for multi-OS testing.
    """
    with VirtualMachineForTests(
        name="rhel-vnc-test",
        image=Images.Rhel.RHEL10_REGISTRY_GUEST_IMG,
        namespace=namespace.name,
        client=unprivileged_client,
        vm_instance_type=VirtualMachineClusterInstancetype(name=U1_SMALL, client=unprivileged_client),
        vm_preference=VirtualMachineClusterPreference(name=RHEL10_PREFERENCE, client=unprivileged_client),
        os_flavor=OS_FLAVOR_RHEL,
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        wait_for_running_vm(vm=vm)
        yield vm


@pytest.fixture(scope="class")
def running_windows_vm(unprivileged_client, namespace):
    """
    Create and start a Windows VM for multi-OS testing.
    """
    with VirtualMachineForTests(
        name="windows-vnc-test",
        image=Images.Windows.WIN2k19_IMG,
        namespace=namespace.name,
        client=unprivileged_client,
        vm_instance_type=VirtualMachineClusterInstancetype(name=U1_SMALL, client=unprivileged_client),
        vm_preference=VirtualMachineClusterPreference(name=OS_FLAVOR_WINDOWS, client=unprivileged_client),
        os_flavor=OS_FLAVOR_WINDOWS,
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        wait_for_running_vm(vm=vm)
        yield vm
