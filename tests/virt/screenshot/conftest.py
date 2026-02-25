import logging

import pytest
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)

from utilities.constants import (
    OS_FLAVOR_RHEL,
    OS_FLAVOR_WINDOWS,
    RHEL10_PREFERENCE,
    U1_SMALL,
    Images,
)
from utilities.virt import (
    VirtualMachineForTests,
    fedora_vm_body,
    running_vm,
    wait_for_running_vm,
)
from utilities.vnc_utils import VNCConnection

LOGGER = logging.getLogger(__name__)


@pytest.fixture(scope="class")
def screenshot_fedora_vm(unprivileged_client, namespace):
    name = "fedora-screenshot"
    with VirtualMachineForTests(
        name=name,
        namespace=namespace.name,
        client=unprivileged_client,
        body=fedora_vm_body(name=name),
    ) as vm:
        running_vm(vm=vm, check_ssh_connectivity=False)
        yield vm


@pytest.fixture(scope="class")
def active_vnc_connection(screenshot_fedora_vm):
    with VNCConnection(vm=screenshot_fedora_vm) as vnc_child:
        LOGGER.info(f"VNC connection established for {screenshot_fedora_vm.name}")
        yield vnc_child


@pytest.fixture(scope="class")
def screenshot_rhel_vm(unprivileged_client, namespace):
    with VirtualMachineForTests(
        name="rhel-screenshot",
        namespace=namespace.name,
        client=unprivileged_client,
        image=Images.Rhel.RHEL10_REGISTRY_GUEST_IMG,
        vm_instance_type=VirtualMachineClusterInstancetype(
            name=U1_SMALL,
            client=unprivileged_client,
        ),
        vm_preference=VirtualMachineClusterPreference(
            name=RHEL10_PREFERENCE,
            client=unprivileged_client,
        ),
        os_flavor=OS_FLAVOR_RHEL,
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        wait_for_running_vm(vm=vm, check_ssh_connectivity=False)
        yield vm


@pytest.fixture(scope="class")
def screenshot_windows_vm(
    unprivileged_client,
    namespace,
    golden_image_data_volume_template_for_test_scope_class,
):
    with VirtualMachineForTests(
        name="win-screenshot",
        namespace=namespace.name,
        client=unprivileged_client,
        os_flavor=OS_FLAVOR_WINDOWS,
        memory_requests=Images.Windows.DEFAULT_MEMORY_SIZE,
        data_volume_template=golden_image_data_volume_template_for_test_scope_class,
    ) as vm:
        wait_for_running_vm(vm=vm, check_ssh_connectivity=False)
        yield vm
