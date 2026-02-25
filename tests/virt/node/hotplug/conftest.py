import pytest
from ocp_resources.template import Template

from tests.utils import clean_up_migration_jobs
from utilities.constants import (
    FOUR_CPU_SOCKETS,
    ONE_CPU_CORE,
    ONE_CPU_THREAD,
    TWO_CPU_SOCKETS,
    VM_MEMORY_GUEST,
)
from utilities.virt import (
    VirtualMachineForTestsFromTemplate,
    running_vm,
)


@pytest.fixture(scope="class")
def max_sockets_vm(
    request,
    namespace,
    unprivileged_client,
    golden_image_data_volume_template_for_test_scope_class,
    modern_cpu_for_migration,
    vmx_disabled_flag,
):
    """Running RHEL VM with CPU hotplug enabled and conservative resource values.

    Uses maxSockets=4 and memory_guest=2Gi to avoid scheduling failures
    on resource-constrained clusters.
    """
    with VirtualMachineForTestsFromTemplate(
        name=request.param["vm_name"],
        labels=Template.generate_template_labels(**request.param["template_labels"]),
        namespace=namespace.name,
        client=unprivileged_client,
        data_volume_template=golden_image_data_volume_template_for_test_scope_class,
        cpu_max_sockets=FOUR_CPU_SOCKETS,
        cpu_sockets=TWO_CPU_SOCKETS,
        cpu_cores=ONE_CPU_CORE,
        cpu_threads=ONE_CPU_THREAD,
        memory_guest=VM_MEMORY_GUEST,
        cpu_model=modern_cpu_for_migration,
        cpu_flags=vmx_disabled_flag,
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.fixture()
def migration_cleanup(admin_client, max_sockets_vm):
    """Clean up migration jobs created by CPU hotplug operations."""
    yield
    clean_up_migration_jobs(client=admin_client, vm=max_sockets_vm)
