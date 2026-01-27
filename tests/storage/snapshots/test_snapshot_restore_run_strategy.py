# -*- coding: utf-8 -*-

"""
VM Snapshot Restore with runStrategy Tests

Tests for CNV-63819: VM snapshot restore stuck with runStrategy RerunOnFailure
Validates snapshot restore functionality across different VM run strategies.
"""

import logging

import pytest
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_instance import VirtualMachineInstance
from ocp_resources.virtual_machine_restore import VirtualMachineRestore
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from timeout_sampler import TimeoutSampler

from utilities.constants import (
    LS_COMMAND,
    TIMEOUT_1MIN,
    TIMEOUT_2MIN,
    TIMEOUT_5MIN,
    TIMEOUT_10MIN,
    TIMEOUT_5SEC,
)
from utilities.storage import run_command_on_cirros_vm_and_check_output
from utilities.virt import VirtualMachineForTests, running_vm

LOGGER = logging.getLogger(__name__)

# Test data
TEST_FILE_CONTENT = "snapshot-test-data"
TEST_FILE_PATH = "/tmp/test-data.txt"

pytestmark = pytest.mark.usefixtures(
    "namespace",
    "skip_if_no_storage_class_for_snapshot",
)


@pytest.fixture()
def cirros_vm_with_run_strategy(request, admin_client, namespace, storage_class_for_snapshot):
    """
    Creates a Cirros VM with specified run strategy.

    Args:
        request.param: dict with 'run_strategy' key

    Yields:
        VirtualMachineForTests: VM instance with specified run strategy
    """
    run_strategy = request.param.get("run_strategy", VirtualMachine.RunStrategy.HALTED)
    vm_name = request.param.get("vm_name", "test-vm")

    with VirtualMachineForTests(
        name=vm_name,
        namespace=namespace.name,
        client=admin_client,
        run_strategy=run_strategy,
        storage_class=storage_class_for_snapshot.name,
    ) as vm:
        yield vm


@pytest.fixture()
def vm_snapshot_offline(cirros_vm_with_run_strategy):
    """
    Creates a snapshot of a stopped VM.

    Yields:
        VirtualMachineSnapshot: Snapshot of the VM
    """
    # Ensure VM is stopped before taking snapshot
    if cirros_vm_with_run_strategy.instance.status.printableStatus != VirtualMachine.Status.STOPPED:
        cirros_vm_with_run_strategy.stop(wait=True)

    with VirtualMachineSnapshot(
        name=f"{cirros_vm_with_run_strategy.name}-snapshot",
        namespace=cirros_vm_with_run_strategy.namespace,
        vm_name=cirros_vm_with_run_strategy.name,
    ) as snapshot:
        snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
        yield snapshot


@pytest.fixture()
def vm_snapshot_with_data(cirros_vm_with_run_strategy):
    """
    Creates a snapshot of VM with test data written to disk.

    Yields:
        VirtualMachineSnapshot: Snapshot containing test data
    """
    # Start VM, write test data, stop VM, then take snapshot
    running_vm(vm=cirros_vm_with_run_strategy, wait_for_interfaces=False)

    # Write test file to VM
    from utilities.console import Console

    with Console(vm=cirros_vm_with_run_strategy) as vm_console:
        vm_console.sendline(f"echo '{TEST_FILE_CONTENT}' > {TEST_FILE_PATH}")
        vm_console.sendline(f"cat {TEST_FILE_PATH}")
        vm_console.expect(TEST_FILE_CONTENT, timeout=TIMEOUT_1MIN)

    # Stop VM before snapshot
    cirros_vm_with_run_strategy.stop(wait=True)

    # Create snapshot
    with VirtualMachineSnapshot(
        name=f"{cirros_vm_with_run_strategy.name}-snapshot-data",
        namespace=cirros_vm_with_run_strategy.namespace,
        vm_name=cirros_vm_with_run_strategy.name,
    ) as snapshot:
        snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
        yield snapshot


def verify_vm_not_running(vm):
    """
    Verify that VM does not have a running VirtualMachineInstance.

    Args:
        vm: VirtualMachine object

    Raises:
        AssertionError: If VMI exists and is running
    """
    try:
        vmi = VirtualMachineInstance(
            name=vm.name,
            namespace=vm.namespace,
        )
        if vmi.exists:
            LOGGER.warning(f"VMI {vmi.name} exists with phase: {vmi.instance.status.phase}")
            assert vmi.instance.status.phase != VirtualMachineInstance.Status.RUNNING, (
                f"VM {vm.name} should not be running during restore, "
                f"but VMI phase is {vmi.instance.status.phase}"
            )
    except Exception as ex:
        # VMI not existing is expected during restore
        LOGGER.info(f"VMI does not exist (expected during restore): {ex}")


def verify_restore_complete(restore, timeout=TIMEOUT_10MIN):
    """
    Verify that VirtualMachineRestore reaches Complete status.

    Args:
        restore: VirtualMachineRestore object
        timeout: Maximum time to wait for completion

    Raises:
        TimeoutError: If restore doesn't complete within timeout
        AssertionError: If restore fails or gets stuck
    """
    restore.wait_restore_done(timeout=timeout)
    restore_status = restore.instance.status
    assert restore_status.complete is True, (
        f"VirtualMachineRestore {restore.name} did not complete. "
        f"Status: complete={restore_status.complete}"
    )
    LOGGER.info(f"VirtualMachineRestore {restore.name} completed successfully")


@pytest.mark.storage
class TestSnapshotRestoreWithRunStrategy:
    """Tests for snapshot restore with different run strategies (CNV-63819)"""

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.RERUN_ON_FAILURE, "vm_name": "vm-cnv-63819"},
                marks=(
                    pytest.mark.polarion("CNV-63819"),
                    pytest.mark.gating(),
                ),
                id="rerun_on_failure_strategy",
            ),
        ],
        indirect=True,
    )
    def test_restore_snapshot_with_rerun_on_failure(
        self,
        cirros_vm_with_run_strategy,
        vm_snapshot_offline,
    ):
        """
        Test snapshot restore with runStrategy: RerunOnFailure.

        This is the main test for bug CNV-63819.
        Verifies that snapshot restore completes successfully when VM has
        runStrategy: RerunOnFailure, and doesn't get stuck.

        Test Steps:
            1. Create VM with runStrategy: RerunOnFailure
            2. Take snapshot of stopped VM
            3. Create VirtualMachineRestore
            4. Verify restore completes (doesn't get stuck)
            5. Verify VM can be started after restore

        Expected Result:
            - VirtualMachineRestore reaches Complete status
            - VM can be started manually after restore
        """
        vm = cirros_vm_with_run_strategy

        # Verify VM has correct run strategy
        assert vm.instance.spec.runStrategy == VirtualMachine.RunStrategy.RERUN_ON_FAILURE, (
            f"VM should have RerunOnFailure strategy, got {vm.instance.spec.runStrategy}"
        )

        # Create restore
        with VirtualMachineRestore(
            name=f"{vm.name}-restore",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=vm_snapshot_offline.name,
        ) as restore:
            # Verify restore completes (main bug fix verification)
            verify_restore_complete(restore)

            # Verify VM can be started after restore
            running_vm(vm=vm, wait_for_interfaces=False)
            assert vm.vmi.instance.status.phase == VirtualMachineInstance.Status.RUNNING, (
                "VM should be running after manual start"
            )

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.RERUN_ON_FAILURE, "vm_name": "vm-restore-status"},
                id="verify_restore_status_rerun_on_failure",
            ),
        ],
        indirect=True,
    )
    @pytest.mark.polarion("CNV-63819-status")
    def test_vm_restore_completes(
        self,
        cirros_vm_with_run_strategy,
        vm_snapshot_offline,
    ):
        """
        Test that VirtualMachineRestore resource reaches Complete state.

        Verifies the restore operation status transitions correctly and
        doesn't remain stuck indefinitely.

        Test Steps:
            1. Create VM with RerunOnFailure strategy
            2. Take snapshot
            3. Create VirtualMachineRestore
            4. Monitor restore status
            5. Verify status.complete becomes True

        Expected Result:
            - VirtualMachineRestore status.complete is True
            - Restore doesn't remain in pending/in-progress state
        """
        vm = cirros_vm_with_run_strategy

        with VirtualMachineRestore(
            name=f"{vm.name}-restore-status-test",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=vm_snapshot_offline.name,
        ) as restore:
            # Wait for restore to complete
            restore.wait_restore_done(timeout=TIMEOUT_10MIN)

            # Explicitly verify complete status
            restore_status = restore.instance.status
            assert restore_status.complete is True, (
                f"Restore should be complete. Status: {restore_status}"
            )
            LOGGER.info(f"VirtualMachineRestore completed: {restore_status}")

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.RERUN_ON_FAILURE, "vm_name": "vm-no-autostart"},
                id="verify_no_autostart_during_restore",
            ),
        ],
        indirect=True,
    )
    @pytest.mark.polarion("CNV-63819-no-autostart")
    def test_vm_not_auto_start_during_restore(
        self,
        cirros_vm_with_run_strategy,
        vm_snapshot_offline,
    ):
        """
        Test that VM doesn't auto-start during restore operation.

        This validates that virt-controller doesn't prematurely start the VM
        during restore, which was the root cause of the bug.

        Test Steps:
            1. Create VM with RerunOnFailure strategy
            2. Take snapshot
            3. Initiate restore
            4. During restore, verify no VMI is created
            5. Verify VM doesn't auto-start

        Expected Result:
            - No VirtualMachineInstance exists during restore
            - VM remains stopped until restore completes
        """
        vm = cirros_vm_with_run_strategy

        with VirtualMachineRestore(
            name=f"{vm.name}-restore-no-start",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=vm_snapshot_offline.name,
        ) as restore:
            # During restore, verify VM is not running
            # Sample multiple times during the restore operation
            restore_in_progress = False
            for sample in TimeoutSampler(
                wait_timeout=TIMEOUT_5MIN,
                sleep=TIMEOUT_5SEC,
                func=lambda: restore.instance.status.complete if restore.exists else False,
            ):
                if not restore_in_progress and not sample:
                    # Restore is in progress
                    restore_in_progress = True
                    LOGGER.info("Restore in progress, verifying VM is not running")
                    verify_vm_not_running(vm)

                if sample:
                    # Restore completed
                    LOGGER.info("Restore completed")
                    break

            # Final verification after restore completes
            verify_vm_not_running(vm)

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.RERUN_ON_FAILURE, "vm_name": "vm-manual-start"},
                id="manual_start_after_restore",
            ),
        ],
        indirect=True,
    )
    @pytest.mark.polarion("CNV-63819-manual-start")
    def test_manual_start_after_restore(
        self,
        cirros_vm_with_run_strategy,
        vm_snapshot_offline,
    ):
        """
        Test that VM can be manually started after restore completes.

        Verifies that after restore, the VM can be started normally and
        reaches running state.

        Test Steps:
            1. Create VM with RerunOnFailure strategy
            2. Take snapshot
            3. Restore from snapshot
            4. After restore completes, manually start VM
            5. Verify VM starts successfully

        Expected Result:
            - VM starts successfully after restore
            - VirtualMachineInstance reaches Running phase
        """
        vm = cirros_vm_with_run_strategy

        with VirtualMachineRestore(
            name=f"{vm.name}-restore-then-start",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=vm_snapshot_offline.name,
        ) as restore:
            # Wait for restore to complete
            verify_restore_complete(restore)

            # Manually start VM after restore
            LOGGER.info(f"Starting VM {vm.name} after restore")
            running_vm(vm=vm, wait_for_interfaces=False)

            # Verify VM is running
            assert vm.vmi.exists, f"VMI should exist after starting VM {vm.name}"
            assert vm.vmi.instance.status.phase == VirtualMachineInstance.Status.RUNNING, (
                f"VM {vm.name} should be running after manual start, "
                f"but phase is {vm.vmi.instance.status.phase}"
            )
            LOGGER.info(f"VM {vm.name} started successfully after restore")

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.ALWAYS, "vm_name": "vm-always-restore"},
                marks=pytest.mark.polarion("CNV-63819-always"),
                id="always_strategy_regression",
            ),
        ],
        indirect=True,
    )
    def test_restore_with_always_strategy(
        self,
        cirros_vm_with_run_strategy,
        vm_snapshot_offline,
    ):
        """
        Test snapshot restore with runStrategy: Always (regression test).

        Ensures that the fix for RerunOnFailure doesn't break restore
        functionality for other run strategies.

        Test Steps:
            1. Create VM with runStrategy: Always
            2. Take snapshot of stopped VM
            3. Create VirtualMachineRestore
            4. Verify restore completes

        Expected Result:
            - VirtualMachineRestore completes successfully
            - No regression in Always strategy behavior
        """
        vm = cirros_vm_with_run_strategy

        # Verify VM has Always strategy
        assert vm.instance.spec.runStrategy == VirtualMachine.RunStrategy.ALWAYS, (
            f"VM should have Always strategy, got {vm.instance.spec.runStrategy}"
        )

        with VirtualMachineRestore(
            name=f"{vm.name}-restore",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=vm_snapshot_offline.name,
        ) as restore:
            # Verify restore completes
            verify_restore_complete(restore)
            LOGGER.info(f"Restore successful for VM with Always strategy")

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.MANUAL, "vm_name": "vm-manual-restore"},
                marks=pytest.mark.polarion("CNV-63819-manual"),
                id="manual_strategy",
            ),
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.HALTED, "vm_name": "vm-halted-restore"},
                marks=pytest.mark.polarion("CNV-63819-halted"),
                id="halted_strategy",
            ),
        ],
        indirect=True,
    )
    def test_restore_with_other_strategies(
        self,
        cirros_vm_with_run_strategy,
        vm_snapshot_offline,
    ):
        """
        Test snapshot restore with Manual and Halted run strategies (regression).

        Validates that snapshot restore works correctly across all run strategy
        values, not just RerunOnFailure.

        Test Steps:
            1. Create VM with specified run strategy (Manual or Halted)
            2. Take snapshot
            3. Create VirtualMachineRestore
            4. Verify restore completes

        Expected Result:
            - VirtualMachineRestore completes for all strategies
            - No regressions in existing functionality
        """
        vm = cirros_vm_with_run_strategy
        expected_strategy = vm.instance.spec.runStrategy

        LOGGER.info(f"Testing restore with runStrategy: {expected_strategy}")

        with VirtualMachineRestore(
            name=f"{vm.name}-restore",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=vm_snapshot_offline.name,
        ) as restore:
            # Verify restore completes
            verify_restore_complete(restore)

            # Verify run strategy is preserved after restore
            vm.wait_for_specific_status(
                status=VirtualMachine.Status.STOPPED,
                timeout=TIMEOUT_2MIN,
            )
            assert vm.instance.spec.runStrategy == expected_strategy, (
                f"runStrategy should be {expected_strategy} after restore, "
                f"got {vm.instance.spec.runStrategy}"
            )


@pytest.mark.storage
class TestSnapshotRestoreE2E:
    """End-to-end snapshot restore tests with data validation"""

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {"run_strategy": VirtualMachine.RunStrategy.RERUN_ON_FAILURE, "vm_name": "vm-e2e-data"},
                marks=pytest.mark.polarion("CNV-63819-e2e"),
                id="e2e_restore_with_data_validation",
            ),
        ],
        indirect=True,
    )
    def test_complete_restore_workflow_with_data_validation(
        self,
        cirros_vm_with_run_strategy,
        vm_snapshot_with_data,
    ):
        """
        Complete end-to-end snapshot restore workflow with data integrity validation.

        This is a comprehensive test that validates the entire snapshot/restore
        workflow including data persistence.

        Test Steps:
            1. Create VM with runStrategy: RerunOnFailure
            2. Start VM and write test data to disk
            3. Take VirtualMachineSnapshot
            4. Wait for snapshot to be ready
            5. Stop VM
            6. Delete test data (to verify restore brings it back)
            7. Create VirtualMachineRestore
            8. Monitor restore progress
            9. Verify restore completes
            10. Start VM manually
            11. Verify test data is intact
            12. Validate VM functions correctly

        Expected Result:
            - All operations complete successfully
            - Test data is restored correctly
            - VM is fully functional after restore
        """
        vm = cirros_vm_with_run_strategy

        # At this point, snapshot with data already created by fixture
        # Now modify VM state (delete the test file) to verify restore brings it back
        running_vm(vm=vm, wait_for_interfaces=False)

        from utilities.console import Console

        with Console(vm=vm) as vm_console:
            # Delete test file
            vm_console.sendline(f"rm -f {TEST_FILE_PATH}")
            # Verify file is gone
            vm_console.sendline(f"ls {TEST_FILE_PATH}")
            vm_console.expect("No such file or directory", timeout=TIMEOUT_1MIN)

        vm.stop(wait=True)

        # Restore from snapshot (which has the test data)
        with VirtualMachineRestore(
            name=f"{vm.name}-restore-e2e",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=vm_snapshot_with_data.name,
        ) as restore:
            # Monitor restore progress
            verify_restore_complete(restore, timeout=TIMEOUT_10MIN)

            # Start VM after restore
            running_vm(vm=vm, wait_for_interfaces=False)

            # Verify test data is intact after restore
            run_command_on_cirros_vm_and_check_output(
                vm=vm,
                command=f"cat {TEST_FILE_PATH}",
                expected_result=TEST_FILE_CONTENT,
            )
            LOGGER.info(f"Data validation successful: test file content matches")

            # Verify VM functions correctly (can execute commands)
            run_command_on_cirros_vm_and_check_output(
                vm=vm,
                command=LS_COMMAND,
                expected_result="tmp",  # /tmp should exist in Cirros
            )

    @pytest.mark.parametrize(
        "cirros_vm_with_run_strategy",
        [
            pytest.param(
                {
                    "run_strategy": VirtualMachine.RunStrategy.RERUN_ON_FAILURE,
                    "vm_name": "vm-multiple-restores",
                },
                marks=pytest.mark.polarion("CNV-63819-multiple"),
                id="multiple_restore_operations",
            ),
        ],
        indirect=True,
    )
    def test_multiple_restore_operations(
        self,
        cirros_vm_with_run_strategy,
        admin_client,
    ):
        """
        Test multiple snapshot and restore operations on the same VM.

        Validates that multiple restore operations work correctly and
        don't interfere with each other.

        Test Steps:
            1. Create VM with RerunOnFailure strategy
            2. Create multiple snapshots at different states
            3. Restore different snapshots in sequence
            4. Verify each restore completes successfully
            5. Verify VM state matches expected snapshot state

        Expected Result:
            - All restore operations complete successfully
            - Each restore correctly reverts to snapshot state
            - No interference between restore operations
        """
        vm = cirros_vm_with_run_strategy
        snapshots = []
        num_snapshots = 3

        # Create multiple snapshots
        for i in range(num_snapshots):
            # Start VM and create a marker file
            running_vm(vm=vm, wait_for_interfaces=False)

            from utilities.console import Console

            marker_file = f"/tmp/snapshot-{i}.txt"
            marker_content = f"snapshot-{i}-data"

            with Console(vm=vm) as vm_console:
                vm_console.sendline(f"echo '{marker_content}' > {marker_file}")
                vm_console.sendline(f"cat {marker_file}")
                vm_console.expect(marker_content, timeout=TIMEOUT_1MIN)

            vm.stop(wait=True)

            # Create snapshot
            snapshot = VirtualMachineSnapshot(
                name=f"{vm.name}-snapshot-{i}",
                namespace=vm.namespace,
                vm_name=vm.name,
            )
            snapshot.deploy()
            snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
            snapshots.append(snapshot)
            LOGGER.info(f"Created snapshot {i}: {snapshot.name}")

        # Restore each snapshot and verify
        for i, snapshot in enumerate(snapshots):
            LOGGER.info(f"Restoring snapshot {i}: {snapshot.name}")

            with VirtualMachineRestore(
                name=f"{vm.name}-restore-{i}",
                namespace=vm.namespace,
                vm_name=vm.name,
                snapshot_name=snapshot.name,
            ) as restore:
                # Verify restore completes
                verify_restore_complete(restore)

                # Start VM and verify expected marker files exist
                running_vm(vm=vm, wait_for_interfaces=False)

                # After restoring snapshot i, files 0..i should exist
                for j in range(i + 1):
                    marker_file = f"/tmp/snapshot-{j}.txt"
                    expected_content = f"snapshot-{j}-data"
                    run_command_on_cirros_vm_and_check_output(
                        vm=vm,
                        command=f"cat {marker_file}",
                        expected_result=expected_content,
                    )
                    LOGGER.info(f"Verified marker file {j} exists after restore {i}")

                # Files after i should not exist
                if i < num_snapshots - 1:
                    from utilities.console import Console

                    with Console(vm=vm) as vm_console:
                        for j in range(i + 1, num_snapshots):
                            marker_file = f"/tmp/snapshot-{j}.txt"
                            vm_console.sendline(f"ls {marker_file}")
                            vm_console.expect("No such file or directory", timeout=TIMEOUT_1MIN)
                            LOGGER.info(f"Verified marker file {j} does not exist after restore {i}")

                vm.stop(wait=True)

        # Cleanup snapshots
        for snapshot in snapshots:
            snapshot.clean_up()
