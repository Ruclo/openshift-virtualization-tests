import logging

import pytest
from ocp_resources.cluster_role import ClusterRole
from ocp_resources.role_binding import RoleBinding

from utilities.constants import UNPRIVILEGED_USER
from utilities.virt import VirtualMachineForTests, fedora_vm_body, running_vm

LOGGER = logging.getLogger(__name__)


@pytest.fixture(scope="session")
def kubevirt_reset_cluster_role(admin_client):
    """Get the kubevirt.io:edit ClusterRole which includes VMI reset permissions."""
    return ClusterRole(name="kubevirt.io:edit", client=admin_client, ensure_exists=True)


@pytest.fixture()
def unprivileged_user_reset_rolebinding(admin_client, namespace, kubevirt_reset_cluster_role):
    """Create RoleBinding to grant VMI reset permissions to unprivileged user."""
    with RoleBinding(
        name="role-bind-kubevirt-reset",
        namespace=namespace.name,
        client=admin_client,
        subjects_kind="User",
        subjects_name=UNPRIVILEGED_USER,
        subjects_namespace=namespace.name,
        role_ref_kind=kubevirt_reset_cluster_role.kind,
        role_ref_name=kubevirt_reset_cluster_role.name,
    ) as role_binding:
        yield role_binding


@pytest.fixture()
def stopped_vm_for_test(namespace, unprivileged_client):
    """Fixture for a stopped VM (no VMI running)."""
    vm_name = "stopped-vm-for-reset-test"
    with VirtualMachineForTests(
        client=unprivileged_client,
        name=vm_name,
        namespace=namespace.name,
        body=fedora_vm_body(name=vm_name),
    ) as vm:
        # Create VM but don't start it (no VMI)
        yield vm


@pytest.fixture()
def paused_vm_for_test(namespace, unprivileged_client):
    """Fixture for a paused VM."""
    vm_name = "paused-vm-for-reset-test"
    with VirtualMachineForTests(
        client=unprivileged_client,
        name=vm_name,
        namespace=namespace.name,
        body=fedora_vm_body(name=vm_name),
    ) as vm:
        # Start the VM first
        running_vm(vm=vm)
        # Then pause it
        vm.privileged_vmi.pause(wait=True)
        yield vm


@pytest.fixture()
def unprivileged_user_vm_for_reset(unprivileged_client, namespace):
    """VM for unprivileged user RBAC testing."""
    name = "namespace-admin-vm-reset"
    with VirtualMachineForTests(
        name=name,
        client=unprivileged_client,
        namespace=namespace.name,
        body=fedora_vm_body(name=name),
    ) as vm:
        running_vm(vm=vm)
        yield vm
