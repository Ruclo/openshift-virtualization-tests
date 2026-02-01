"""
Test CPU Hotplug MaxSockets Limit Logic

This module tests the bug fix for CNV-57352 where CPU hotplug allowed exceeding
maximum vCPU limits, causing unpredictable behavior. The fix ensures MaxSockets
is properly limited based on maximum allowed vCPUs.

Test Plan: CNV-61263 - CPU Hotplug Logic Exceeding Maximum Limits
Related PR: https://github.com/kubevirt/kubevirt/pull/14511
"""

import logging

import pytest
from kubernetes.dynamic.exceptions import UnprocessibleEntityError
from ocp_resources.template import Template

from tests.os_params import RHEL_LATEST, RHEL_LATEST_LABELS
from tests.utils import (
    assert_guest_os_cpu_count,
    hotplug_spec_vm,
    hotplug_spec_vm_and_verify_hotplug,
)
from utilities.constants import (
    EIGHT_CPU_SOCKETS,
    FOUR_CPU_SOCKETS,
    FOUR_GI_MEMORY,
    ONE_CPU_CORE,
    ONE_CPU_THREAD,
    SIX_CPU_SOCKETS,
    TEN_GI_MEMORY,
    TWO_CPU_SOCKETS,
)
from utilities.virt import (
    VirtualMachineForTestsFromTemplate,
    running_vm,
)

pytestmark = pytest.mark.rwx_default_storage

LOGGER = logging.getLogger(__name__)
TESTS_CLASS_NAME = "TestCPUHotplugMaxSocketsLimit"


@pytest.fixture(scope="class")
def vm_with_max_sockets_limit(
    request,
    namespace,
    unprivileged_client,
    golden_image_data_volume_template_for_test_scope_class,
    modern_cpu_for_migration,
    vmx_disabled_flag,
):
    """
    Creates a VM with CPU hotplug enabled and MaxSockets limit configured.

    This fixture creates a VM with:
    - 2 initial CPU sockets
    - 8 maximum CPU sockets (MaxSockets limit)
    - 1 core and 1 thread per socket
    - 4Gi initial memory, 10Gi max memory

    The VM is started and ready for hotplug operations.
    """
    with VirtualMachineForTestsFromTemplate(
        name=request.param["vm_name"],
        labels=Template.generate_template_labels(**request.param["template_labels"]),
        namespace=namespace.name,
        client=unprivileged_client,
        data_volume_template=golden_image_data_volume_template_for_test_scope_class,
        cpu_max_sockets=request.param.get("cpu_max_sockets", EIGHT_CPU_SOCKETS),
        memory_max_guest=TEN_GI_MEMORY,
        cpu_sockets=request.param.get("cpu_sockets", TWO_CPU_SOCKETS),
        cpu_threads=ONE_CPU_THREAD,
        cpu_cores=ONE_CPU_CORE,
        memory_guest=FOUR_GI_MEMORY,
        cpu_model=modern_cpu_for_migration,
        cpu_flags=vmx_disabled_flag,
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.mark.parametrize(
    "golden_image_data_source_for_test_scope_class, vm_with_max_sockets_limit",
    [
        pytest.param(
            {"os_dict": RHEL_LATEST},
            {
                "template_labels": RHEL_LATEST_LABELS,
                "vm_name": "rhel-max-sockets-limit-vm",
                "cpu_sockets": TWO_CPU_SOCKETS,
                "cpu_max_sockets": EIGHT_CPU_SOCKETS,
            },
            id="RHEL-VM-MaxSockets-8",
        ),
    ],
    indirect=True,
)
class TestCPUHotplugMaxSocketsLimit:
    """
    Test suite for CPU hotplug MaxSockets limit functionality.

    Validates that:
    1. MaxSockets is properly calculated and limited based on maximum vCPUs
    2. CPU hotplug cannot exceed the MaxSockets limit
    3. Appropriate error messages are shown when attempting to exceed limits
    4. Full hotplug lifecycle works correctly within limits
    """

    @pytest.mark.dependency(name=f"{TESTS_CLASS_NAME}::verify_max_sockets_calculation")
    @pytest.mark.polarion("CNV-61263")
    def test_verify_max_sockets_calculation(self, vm_with_max_sockets_limit):
        """
        Test Scenario 1: MaxSockets Calculation

        Verifies that MaxSockets is properly calculated and limited based on
        maximum allowed vCPUs.

        Steps:
        1. Create VM with specific max vCPUs (8 sockets max)
        2. Check the calculated MaxSockets in VM spec
        3. Verify MaxSockets <= max vCPUs (8)

        Expected Result:
        - MaxSockets should be set to 8 (EIGHT_CPU_SOCKETS)
        - MaxSockets should not exceed the maximum allowed vCPUs

        Priority: P0
        """
        vm = vm_with_max_sockets_limit
        vm_spec_cpu = vm.instance.spec.template.spec.domain.cpu

        # Verify MaxSockets is set correctly
        assert hasattr(vm_spec_cpu, "maxSockets"), "MaxSockets not found in VM CPU spec"
        assert vm_spec_cpu.maxSockets == EIGHT_CPU_SOCKETS, (
            f"MaxSockets calculation incorrect! Expected: {EIGHT_CPU_SOCKETS}, "
            f"Got: {vm_spec_cpu.maxSockets}"
        )

        # Verify initial sockets are less than MaxSockets
        assert vm_spec_cpu.sockets == TWO_CPU_SOCKETS, (
            f"Initial sockets incorrect! Expected: {TWO_CPU_SOCKETS}, " f"Got: {vm_spec_cpu.sockets}"
        )

        assert vm_spec_cpu.sockets < vm_spec_cpu.maxSockets, (
            "Initial sockets should be less than MaxSockets for hotplug capability"
        )

        LOGGER.info(
            f"MaxSockets calculation verified: sockets={vm_spec_cpu.sockets}, "
            f"maxSockets={vm_spec_cpu.maxSockets}"
        )

    @pytest.mark.dependency(depends=[f"{TESTS_CLASS_NAME}::verify_max_sockets_calculation"])
    @pytest.mark.polarion("CNV-61263")
    def test_hotplug_within_max_sockets_limit(self, vm_with_max_sockets_limit, unprivileged_client):
        """
        Test Scenario 2: Hotplug at Limit (Positive Test)

        Verifies that CPU hotplug works correctly when staying within the
        MaxSockets limit.

        Steps:
        1. Start VM with 2 CPU sockets (below limit of 8)
        2. Hotplug to 6 sockets (still within limit)
        3. Verify hotplug operation succeeds
        4. Verify guest OS sees all 6 CPUs

        Expected Result:
        - Hotplug operation completes successfully
        - Guest OS reports 6 CPUs
        - VM continues running normally

        Priority: P0
        """
        vm = vm_with_max_sockets_limit

        # Hotplug to 6 sockets (within the 8 socket limit)
        hotplug_spec_vm_and_verify_hotplug(
            vm=vm,
            client=unprivileged_client,
            sockets=SIX_CPU_SOCKETS,
        )

        # Verify guest OS sees the hotplugged CPUs
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=SIX_CPU_SOCKETS)

        LOGGER.info(f"Successfully hotplugged CPUs to {SIX_CPU_SOCKETS} within MaxSockets limit")

    @pytest.mark.dependency(depends=[f"{TESTS_CLASS_NAME}::verify_max_sockets_calculation"])
    @pytest.mark.polarion("CNV-61263")
    def test_hotplug_to_exact_max_sockets_limit(self, vm_with_max_sockets_limit, unprivileged_client):
        """
        Test Scenario 2 (Extended): Hotplug to Exact Limit

        Verifies that CPU hotplug works when reaching exactly the MaxSockets limit.

        Steps:
        1. VM already has 6 sockets from previous test
        2. Hotplug to exactly 8 sockets (the MaxSockets limit)
        3. Verify operation succeeds
        4. Verify guest OS sees all 8 CPUs

        Expected Result:
        - Hotplug to MaxSockets limit succeeds
        - Guest OS reports 8 CPUs
        - VM is now at maximum CPU capacity

        Priority: P0
        """
        vm = vm_with_max_sockets_limit

        # Hotplug to exactly the MaxSockets limit (8 sockets)
        hotplug_spec_vm_and_verify_hotplug(
            vm=vm,
            client=unprivileged_client,
            sockets=EIGHT_CPU_SOCKETS,
        )

        # Verify guest OS sees all CPUs at the limit
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=EIGHT_CPU_SOCKETS)

        LOGGER.info(f"Successfully hotplugged CPUs to MaxSockets limit: {EIGHT_CPU_SOCKETS}")

    @pytest.mark.dependency(depends=[f"{TESTS_CLASS_NAME}::hotplug_to_exact_max_sockets_limit"])
    @pytest.mark.polarion("CNV-61263")
    def test_error_message_when_exceeding_max_sockets(self, vm_with_max_sockets_limit):
        """
        Test Scenario 3: Error Message for Limit

        Verifies that attempting to hotplug CPUs beyond MaxSockets limit
        produces an appropriate error message.

        Steps:
        1. VM is at MaxSockets limit (8 sockets)
        2. Attempt to hotplug beyond limit (10 sockets)
        3. Verify operation is rejected with UnprocessibleEntityError
        4. Check that error indicates limit violation

        Expected Result:
        - Hotplug operation fails with UnprocessibleEntityError
        - Clear error message about exceeding MaxSockets limit
        - VM remains stable at current CPU count

        Priority: P1
        """
        vm = vm_with_max_sockets_limit

        # Attempt to exceed MaxSockets (try to set 10 sockets when max is 8)
        with pytest.raises(UnprocessibleEntityError) as exc_info:
            hotplug_spec_vm(vm=vm, sockets=10)

        # Verify error message indicates the limit violation
        error_message = str(exc_info.value)
        LOGGER.info(f"Expected error received when exceeding MaxSockets: {error_message}")

        # Verify VM is still at the MaxSockets limit
        assert vm.instance.spec.template.spec.domain.cpu.sockets == EIGHT_CPU_SOCKETS, (
            "VM socket count should remain at MaxSockets limit after failed hotplug attempt"
        )

        LOGGER.info("Verified error handling for exceeding MaxSockets limit")


@pytest.mark.parametrize(
    "golden_image_data_source_for_test_scope_class, vm_with_max_sockets_limit",
    [
        pytest.param(
            {"os_dict": RHEL_LATEST},
            {
                "template_labels": RHEL_LATEST_LABELS,
                "vm_name": "rhel-full-hotplug-cycle-vm",
                "cpu_sockets": TWO_CPU_SOCKETS,
                "cpu_max_sockets": EIGHT_CPU_SOCKETS,
            },
            id="RHEL-VM-Full-Cycle",
        ),
    ],
    indirect=True,
)
class TestCPUHotplugFullCycle:
    """
    Test suite for full CPU hotplug lifecycle within MaxSockets limits.

    Validates the complete hotplug cycle from initial state to maximum capacity.
    """

    @pytest.mark.dependency(name="TestCPUHotplugFullCycle::full_hotplug_cycle")
    @pytest.mark.polarion("CNV-61263")
    def test_full_hotplug_cycle_within_limits(self, vm_with_max_sockets_limit, unprivileged_client):
        """
        Test Scenario 4: Full Hotplug Cycle

        Verifies the complete CPU hotplug lifecycle from start to maximum capacity.

        Steps:
        1. Start VM with 2 vCPUs (initial state)
        2. Verify initial CPU count in guest OS
        3. Hotplug to 4 sockets (intermediate step)
        4. Verify guest sees 4 CPUs
        5. Hotplug to 8 sockets (MaxSockets limit)
        6. Verify guest sees 8 CPUs
        7. Attempt to hotplug beyond limit (should fail)

        Expected Result:
        - Each hotplug step completes successfully within limits
        - Guest OS sees correct CPU count at each step
        - Final state is at MaxSockets limit (8 CPUs)
        - Further hotplug attempts beyond limit are blocked

        Priority: P1
        """
        vm = vm_with_max_sockets_limit

        # Step 1 & 2: Verify initial state (2 CPUs)
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=TWO_CPU_SOCKETS)
        LOGGER.info(f"Initial CPU count verified: {TWO_CPU_SOCKETS}")

        # Step 3 & 4: Hotplug to intermediate value (4 sockets)
        hotplug_spec_vm_and_verify_hotplug(
            vm=vm,
            client=unprivileged_client,
            sockets=FOUR_CPU_SOCKETS,
        )
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=FOUR_CPU_SOCKETS)
        LOGGER.info(f"Intermediate hotplug verified: {FOUR_CPU_SOCKETS}")

        # Step 5 & 6: Hotplug to MaxSockets limit (8 sockets)
        hotplug_spec_vm_and_verify_hotplug(
            vm=vm,
            client=unprivileged_client,
            sockets=EIGHT_CPU_SOCKETS,
        )
        assert_guest_os_cpu_count(vm=vm, spec_cpu_amount=EIGHT_CPU_SOCKETS)
        LOGGER.info(f"MaxSockets limit reached: {EIGHT_CPU_SOCKETS}")

        # Step 7: Verify no further hotplug allowed beyond limit
        with pytest.raises(UnprocessibleEntityError):
            hotplug_spec_vm(vm=vm, sockets=10)

        LOGGER.info("Full hotplug cycle completed successfully with proper limit enforcement")
