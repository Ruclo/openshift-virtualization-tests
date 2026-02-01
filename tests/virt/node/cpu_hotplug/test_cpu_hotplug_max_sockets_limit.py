"""
CPU Hotplug Logic Exceeding Maximum Limits Tests

This module tests the MaxSockets limit functionality to ensure CPU hotplug
cannot exceed maximum vCPU limits, preventing resource overcommit and
unpredictable guest behavior.

Test Plan Reference: CNV-61263 / CNV-57352
"""

import pytest
from kubernetes.dynamic.exceptions import UnprocessibleEntityError
from ocp_resources.resource import ResourceEditor

from tests.os_params import RHEL_LATEST, RHEL_LATEST_LABELS
from tests.utils import assert_guest_os_cpu_count, hotplug_spec_vm
from utilities.constants import (
    EIGHT_CPU_SOCKETS,
    FOUR_CPU_SOCKETS,
    FOUR_GI_MEMORY,
    ONE_CPU_CORE,
    ONE_CPU_THREAD,
    SIX_CPU_SOCKETS,
    TEN_CPU_SOCKETS,
    TEN_GI_MEMORY,
    TWO_CPU_SOCKETS,
)
from utilities.virt import VirtualMachineForTestsFromTemplate, running_vm

pytestmark = pytest.mark.usefixtures("skip_if_no_common_modern_cpu")


@pytest.fixture(scope="class")
def vm_with_max_sockets_limit(
    request,
    namespace,
    unprivileged_client,
    golden_image_data_volume_template_for_test_scope_class,
    modern_cpu_for_migration,
    vmx_disabled_flag,
):
    """Create a VM with MaxSockets limit configured for hotplug testing."""
    max_sockets = request.param.get("max_sockets", EIGHT_CPU_SOCKETS)
    initial_sockets = request.param.get("initial_sockets", TWO_CPU_SOCKETS)

    with VirtualMachineForTestsFromTemplate(
        name=f"vm-max-sockets-{max_sockets}",
        labels=RHEL_LATEST_LABELS,
        namespace=namespace.name,
        client=unprivileged_client,
        data_volume_template=golden_image_data_volume_template_for_test_scope_class,
        cpu_max_sockets=max_sockets,
        cpu_sockets=initial_sockets,
        cpu_cores=ONE_CPU_CORE,
        cpu_threads=ONE_CPU_THREAD,
        memory_guest=FOUR_GI_MEMORY,
        memory_max_guest=TEN_GI_MEMORY,
        cpu_model=modern_cpu_for_migration,
        cpu_flags=vmx_disabled_flag,
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.mark.parametrize(
    "golden_image_data_source_for_test_scope_class",
    [pytest.param({"os_dict": RHEL_LATEST}, id="RHEL-VM")],
    indirect=True,
)
@pytest.mark.parametrize(
    "vm_with_max_sockets_limit",
    [
        pytest.param(
            {"max_sockets": EIGHT_CPU_SOCKETS, "initial_sockets": TWO_CPU_SOCKETS},
            id="max_8_initial_2",
        )
    ],
    indirect=True,
)
class TestCPUHotplugMaxSocketsLimit:
    """Test suite for CPU hotplug MaxSockets limit functionality."""

    @pytest.mark.polarion("CNV-61263-1")
    @pytest.mark.gating
    @pytest.mark.dependency(name="TestCPUHotplugMaxSocketsLimit::test_max_sockets_calculation")
    def test_max_sockets_calculation(self, vm_with_max_sockets_limit):
        """
        Scenario 1: MaxSockets Calculation

        Verify that MaxSockets is properly limited based on max vCPUs.

        Steps:
        1. Create VM with specific max vCPUs
        2. Check calculated MaxSockets
        3. Verify MaxSockets <= max vCPUs

        Expected: MaxSockets properly limited
        """
        vm = vm_with_max_sockets_limit
        vmi_spec = vm.vmi.instance.spec

        # Verify MaxSockets is set in VMI spec
        max_sockets = vmi_spec.domain.cpu.get("maxSockets")
        assert max_sockets is not None, "MaxSockets not set in VMI spec"
        assert max_sockets == EIGHT_CPU_SOCKETS, (
            f"MaxSockets mismatch: expected {EIGHT_CPU_SOCKETS}, got {max_sockets}"
        )

        # Verify current sockets are within limit
        current_sockets = vmi_spec.domain.cpu.sockets
        assert current_sockets <= max_sockets, (
            f"Current sockets {current_sockets} exceed MaxSockets {max_sockets}"
        )

    @pytest.mark.polarion("CNV-61263-2")
    @pytest.mark.gating
    @pytest.mark.dependency(
        name="TestCPUHotplugMaxSocketsLimit::test_hotplug_within_limit",
        depends=["TestCPUHotplugMaxSocketsLimit::test_max_sockets_calculation"],
    )
    def test_hotplug_within_limit(self, vm_with_max_sockets_limit):
        """
        Scenario 2: Hotplug Within Limit

        Verify CPU hotplug works correctly within MaxSockets limit.

        Steps:
        1. Start VM with CPUs below limit
        2. Hotplug additional CPUs within limit
        3. Verify operation succeeds
        4. Verify guest sees correct CPU count

        Expected: Hotplug succeeds within limits
        """
        vm = vm_with_max_sockets_limit

        # Hotplug to 6 sockets (within limit of 8)
        hotplug_spec_vm(vm=vm, sockets=SIX_CPU_SOCKETS)

        # Wait for VMI to reflect the change
        vm.vmi.wait_for_status(status=vm.vmi.Status.RUNNING, timeout=120)

        # Verify VMI spec reflects the hotplugged sockets
        vmi_spec = vm.vmi.instance.spec
        assert vmi_spec.domain.cpu.sockets == SIX_CPU_SOCKETS, (
            f"VMI sockets mismatch: expected {SIX_CPU_SOCKETS}, "
            f"got {vmi_spec.domain.cpu.sockets}"
        )

        # Verify guest OS sees the correct CPU count
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=SIX_CPU_SOCKETS)

    @pytest.mark.polarion("CNV-61263-3")
    @pytest.mark.gating
    @pytest.mark.dependency(depends=["TestCPUHotplugMaxSocketsLimit::test_hotplug_within_limit"])
    def test_hotplug_blocked_at_limit(self, vm_with_max_sockets_limit):
        """
        Scenario 3: Hotplug Blocked at Limit

        Verify that hotplug cannot exceed MaxSockets limit.

        Steps:
        1. VM running near max vCPUs
        2. Attempt to hotplug beyond limit
        3. Verify operation blocked with error

        Expected: Cannot exceed max vCPUs, error message received
        """
        vm = vm_with_max_sockets_limit

        # Attempt to hotplug beyond the limit (8 max, trying 10)
        with pytest.raises(UnprocessibleEntityError) as exc_info:
            hotplug_spec_vm(vm=vm, sockets=TEN_CPU_SOCKETS)

        # Verify error message indicates limit violation
        error_message = str(exc_info.value)
        assert "sockets" in error_message.lower() or "cpu" in error_message.lower(), (
            f"Error message doesn't mention CPU/sockets limit: {error_message}"
        )

    @pytest.mark.polarion("CNV-61263-4")
    @pytest.mark.dependency(depends=["TestCPUHotplugMaxSocketsLimit::test_max_sockets_calculation"])
    def test_hotplug_to_exact_limit(self, vm_with_max_sockets_limit):
        """
        Scenario 4: Hotplug to Exact Limit

        Verify hotplug to exactly the MaxSockets limit works correctly.

        Steps:
        1. Start VM with CPUs below limit
        2. Hotplug to exact MaxSockets value
        3. Verify operation succeeds
        4. Verify no further hotplug allowed

        Expected: Can reach exact limit, but not exceed it
        """
        vm = vm_with_max_sockets_limit

        # Hotplug to exact limit (8 sockets)
        hotplug_spec_vm(vm=vm, sockets=EIGHT_CPU_SOCKETS)

        # Wait for VMI to reflect the change
        vm.vmi.wait_for_status(status=vm.vmi.Status.RUNNING, timeout=120)

        # Verify VMI spec reflects the maximum sockets
        vmi_spec = vm.vmi.instance.spec
        assert vmi_spec.domain.cpu.sockets == EIGHT_CPU_SOCKETS, (
            f"VMI sockets mismatch at limit: expected {EIGHT_CPU_SOCKETS}, "
            f"got {vmi_spec.domain.cpu.sockets}"
        )

        # Verify guest OS sees the correct CPU count
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=EIGHT_CPU_SOCKETS)

        # Verify cannot exceed the limit
        with pytest.raises(UnprocessibleEntityError):
            hotplug_spec_vm(vm=vm, sockets=TEN_CPU_SOCKETS)


@pytest.mark.parametrize(
    "golden_image_data_source_for_test_scope_class",
    [pytest.param({"os_dict": RHEL_LATEST}, id="RHEL-VM")],
    indirect=True,
)
@pytest.mark.parametrize(
    "vm_with_max_sockets_limit",
    [
        pytest.param(
            {"max_sockets": FOUR_CPU_SOCKETS, "initial_sockets": TWO_CPU_SOCKETS},
            id="max_4_initial_2",
        )
    ],
    indirect=True,
)
class TestCPUHotplugDifferentMaxLimits:
    """Test CPU hotplug with different MaxSockets configurations."""

    @pytest.mark.polarion("CNV-61263-5")
    def test_full_hotplug_cycle_with_lower_limit(self, vm_with_max_sockets_limit):
        """
        Full Hotplug Cycle with Lower MaxSockets

        Verify full hotplug cycle works with different MaxSockets values.

        Steps:
        1. Start VM with 2 vCPUs (max 4)
        2. Hotplug to max allowed (4)
        3. Verify guest sees all CPUs
        4. Verify no further hotplug allowed

        Expected: Full cycle works within configured limits
        """
        vm = vm_with_max_sockets_limit

        # Initial verification
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=TWO_CPU_SOCKETS)

        # Hotplug to maximum (4 sockets)
        hotplug_spec_vm(vm=vm, sockets=FOUR_CPU_SOCKETS)

        # Wait for VMI update
        vm.vmi.wait_for_status(status=vm.vmi.Status.RUNNING, timeout=120)

        # Verify VMI and guest OS
        vmi_spec = vm.vmi.instance.spec
        assert vmi_spec.domain.cpu.sockets == FOUR_CPU_SOCKETS
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=FOUR_CPU_SOCKETS)

        # Verify cannot exceed this lower limit
        with pytest.raises(UnprocessibleEntityError):
            hotplug_spec_vm(vm=vm, sockets=SIX_CPU_SOCKETS)
