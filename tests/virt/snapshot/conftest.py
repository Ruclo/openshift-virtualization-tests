# -*- coding: utf-8 -*-

"""
Shared fixtures for VM snapshot restore tests with runStrategy RerunOnFailure.

This module provides common fixtures for VM snapshot and restore testing,
including VM creation with different run strategies, snapshot creation,
and data validation utilities.
"""

import logging
import shlex

import pytest
from ocp_resources.datavolume import DataVolume
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from pyhelper_utils.shell import run_ssh_commands

from utilities.constants import OS_FLAVOR_CIRROS, TIMEOUT_10MIN, Images
from utilities.storage import create_dv, create_vm_from_dv
from utilities.virt import running_vm

LOGGER = logging.getLogger(__name__)


@pytest.fixture()
def vm_with_rerun_on_failure(
    namespace,
    unprivileged_client,
    storage_class_for_snapshot,
):
    """
    Create a VM with runStrategy: RerunOnFailure.

    Yields:
        VirtualMachine: VM resource with RerunOnFailure run strategy
    """
    vm_name = "vm-rerun-on-failure"
    dv_name = f"{vm_name}-dv"

    LOGGER.info(f"Creating DataVolume {dv_name} for VM with RerunOnFailure strategy")

    with create_dv(
        dv_name=dv_name,
        namespace=namespace.name,
        storage_class=storage_class_for_snapshot,
        url=Images.Cirros.QCOW2_IMG_GZ,
        size="1Gi",
        client=unprivileged_client,
    ) as dv:
        dv.wait_for_dv_success(timeout=TIMEOUT_10MIN)

        LOGGER.info(f"Creating VM {vm_name} with runStrategy: RerunOnFailure")
        with create_vm_from_dv(
            vm_name=vm_name,
            dv=dv,
            start=False,
            client=unprivileged_client,
        ) as vm:
            # Set runStrategy to RerunOnFailure
            vm.instance.spec.runStrategy = VirtualMachine.RunStrategy.RERUNONFAILURE
            vm.update()

            yield vm


@pytest.fixture()
def vm_with_run_strategy(
    namespace,
    unprivileged_client,
    storage_class_for_snapshot,
    request,
):
    """
    Create a VM with specified run strategy.

    Args:
        request.param (str): Run strategy (Always, Manual, Halted, RerunOnFailure, Once)

    Yields:
        VirtualMachine: VM resource with specified run strategy
    """
    run_strategy = request.param
    vm_name = f"vm-{run_strategy.lower()}"
    dv_name = f"{vm_name}-dv"

    LOGGER.info(f"Creating DataVolume {dv_name} for VM with {run_strategy} strategy")

    with create_dv(
        dv_name=dv_name,
        namespace=namespace.name,
        storage_class=storage_class_for_snapshot,
        url=Images.Cirros.QCOW2_IMG_GZ,
        size="1Gi",
        client=unprivileged_client,
    ) as dv:
        dv.wait_for_dv_success(timeout=TIMEOUT_10MIN)

        LOGGER.info(f"Creating VM {vm_name} with runStrategy: {run_strategy}")
        with create_vm_from_dv(
            vm_name=vm_name,
            dv=dv,
            start=False,
            client=unprivileged_client,
        ) as vm:
            # Set runStrategy
            vm.instance.spec.runStrategy = run_strategy
            vm.update()

            yield vm


@pytest.fixture()
def running_vm_with_rerun_on_failure(vm_with_rerun_on_failure):
    """
    Start VM with RerunOnFailure and wait for Running state.

    Yields:
        VirtualMachine: Running VM with RerunOnFailure strategy
    """
    vm = vm_with_rerun_on_failure
    LOGGER.info(f"Starting VM {vm.name}")
    vm.start(wait=True)
    running_vm(vm=vm)
    LOGGER.info(f"VM {vm.name} is running")
    yield vm


@pytest.fixture()
def vm_snapshot(running_vm_with_rerun_on_failure):
    """
    Create VirtualMachineSnapshot from running VM.

    Yields:
        VirtualMachineSnapshot: Ready snapshot resource
    """
    vm = running_vm_with_rerun_on_failure
    snapshot_name = f"{vm.name}-snapshot"

    LOGGER.info(f"Creating VirtualMachineSnapshot {snapshot_name} for VM {vm.name}")

    with VirtualMachineSnapshot(
        name=snapshot_name,
        namespace=vm.namespace,
        vm_name=vm.name,
    ) as snapshot:
        LOGGER.info(f"Waiting for snapshot {snapshot_name} to be ready")
        snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
        LOGGER.info(f"Snapshot {snapshot_name} is ready")
        yield snapshot


@pytest.fixture()
def stopped_vm_with_snapshot(running_vm_with_rerun_on_failure, vm_snapshot):
    """
    VM with snapshot, in stopped state.

    Yields:
        tuple: (VirtualMachine, VirtualMachineSnapshot) - VM stopped, snapshot ready
    """
    vm = running_vm_with_rerun_on_failure
    snapshot = vm_snapshot

    LOGGER.info(f"Stopping VM {vm.name}")
    vm.stop(wait=True)
    LOGGER.info(f"VM {vm.name} is stopped")

    yield vm, snapshot


@pytest.fixture()
def running_vm_with_snapshot(running_vm_with_rerun_on_failure, vm_snapshot):
    """
    Running VM with snapshot created.

    Yields:
        tuple: (VirtualMachine, VirtualMachineSnapshot) - VM running, snapshot ready
    """
    vm = running_vm_with_rerun_on_failure
    snapshot = vm_snapshot
    yield vm, snapshot


@pytest.fixture()
def vm_with_data_and_snapshot_restored(
    running_vm_with_rerun_on_failure,
    vm_snapshot,
):
    """
    VM with test data written before snapshot, modified after, and then restored.

    Yields:
        tuple: (VirtualMachine, str, str) - Running restored VM, test file path, expected content
    """
    vm = running_vm_with_rerun_on_failure
    snapshot = vm_snapshot
    test_file = "/data/before-snapshot.txt"
    after_file = "/data/after-snapshot.txt"
    expected_content = "original-data"

    # Create directory and write file before snapshot was taken
    # (snapshot was already created in vm_snapshot fixture)
    # This means we need to write the file, create snapshot, then write another file

    # Actually, we need to restructure this - snapshot is already created
    # Let's write files in proper order for this test

    LOGGER.info("Writing test data files for snapshot restore test")

    # Create directory
    run_ssh_commands(host=vm.ssh_exec, commands=[shlex.split("mkdir -p /data")])

    # Write before-snapshot file
    run_ssh_commands(
        host=vm.ssh_exec,
        commands=[shlex.split(f"echo '{expected_content}' > {test_file}")],
    )

    # Create a new snapshot with the data
    snapshot_with_data_name = f"{vm.name}-snapshot-with-data"
    with VirtualMachineSnapshot(
        name=snapshot_with_data_name,
        namespace=vm.namespace,
        vm_name=vm.name,
    ) as data_snapshot:
        data_snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)

        # Write after-snapshot file
        run_ssh_commands(
            host=vm.ssh_exec,
            commands=[shlex.split(f"echo 'new-data' > {after_file}")],
        )

        # Stop VM
        vm.stop(wait=True)

        # Restore from snapshot
        from ocp_resources.virtual_machine_restore import VirtualMachineRestore

        with VirtualMachineRestore(
            name=f"{vm.name}-restore-data",
            namespace=vm.namespace,
            vm_name=vm.name,
            snapshot_name=data_snapshot.name,
        ) as restore:
            restore.wait_restore_done(timeout=TIMEOUT_10MIN)

    # Start VM after restore
    vm.start(wait=True)
    running_vm(vm=vm)

    yield vm, test_file, expected_content


@pytest.fixture()
def vm_with_run_strategy_and_snapshot(
    vm_with_run_strategy,
):
    """
    VM with specified run strategy and snapshot created.

    Yields:
        tuple: (VirtualMachine, VirtualMachineSnapshot)
    """
    vm = vm_with_run_strategy
    run_strategy = vm.instance.spec.runStrategy

    # Start VM if strategy allows (not Halted)
    if run_strategy != VirtualMachine.RunStrategy.HALTED:
        vm.start(wait=True)
        running_vm(vm=vm)

    snapshot_name = f"{vm.name}-snapshot"
    with VirtualMachineSnapshot(
        name=snapshot_name,
        namespace=vm.namespace,
        vm_name=vm.name,
    ) as snapshot:
        snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)

        # Stop VM if it's running
        if run_strategy != VirtualMachine.RunStrategy.HALTED:
            vm.stop(wait=True)

        yield vm, snapshot


@pytest.fixture()
def vm_with_always_strategy_stopped_with_snapshot(
    namespace,
    unprivileged_client,
    storage_class_for_snapshot,
):
    """
    VM with runStrategy: Always, snapshot created, VM stopped.

    Yields:
        tuple: (VirtualMachine, VirtualMachineSnapshot)
    """
    vm_name = "vm-always"
    dv_name = f"{vm_name}-dv"

    with create_dv(
        dv_name=dv_name,
        namespace=namespace.name,
        storage_class=storage_class_for_snapshot,
        url=Images.Cirros.QCOW2_IMG_GZ,
        size="1Gi",
        client=unprivileged_client,
    ) as dv:
        dv.wait_for_dv_success(timeout=TIMEOUT_10MIN)

        with create_vm_from_dv(
            vm_name=vm_name,
            dv=dv,
            start=False,
            client=unprivileged_client,
        ) as vm:
            vm.instance.spec.runStrategy = VirtualMachine.RunStrategy.ALWAYS
            vm.update()

            vm.start(wait=True)
            running_vm(vm=vm)

            with VirtualMachineSnapshot(
                name=f"{vm_name}-snapshot",
                namespace=vm.namespace,
                vm_name=vm.name,
            ) as snapshot:
                snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
                vm.stop(wait=True)
                yield vm, snapshot


@pytest.fixture()
def vm_with_manual_strategy_stopped_with_snapshot(
    namespace,
    unprivileged_client,
    storage_class_for_snapshot,
):
    """
    VM with runStrategy: Manual, snapshot created, VM stopped.

    Yields:
        tuple: (VirtualMachine, VirtualMachineSnapshot)
    """
    vm_name = "vm-manual"
    dv_name = f"{vm_name}-dv"

    with create_dv(
        dv_name=dv_name,
        namespace=namespace.name,
        storage_class=storage_class_for_snapshot,
        url=Images.Cirros.QCOW2_IMG_GZ,
        size="1Gi",
        client=unprivileged_client,
    ) as dv:
        dv.wait_for_dv_success(timeout=TIMEOUT_10MIN)

        with create_vm_from_dv(
            vm_name=vm_name,
            dv=dv,
            start=False,
            client=unprivileged_client,
        ) as vm:
            vm.instance.spec.runStrategy = VirtualMachine.RunStrategy.MANUAL
            vm.update()

            vm.start(wait=True)
            running_vm(vm=vm)

            with VirtualMachineSnapshot(
                name=f"{vm_name}-snapshot",
                namespace=vm.namespace,
                vm_name=vm.name,
            ) as snapshot:
                snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
                vm.stop(wait=True)
                yield vm, snapshot


@pytest.fixture()
def vm_with_halted_strategy_with_snapshot(
    namespace,
    unprivileged_client,
    storage_class_for_snapshot,
):
    """
    VM with runStrategy: Halted and snapshot created (VM never started).

    Yields:
        tuple: (VirtualMachine, VirtualMachineSnapshot)
    """
    vm_name = "vm-halted"
    dv_name = f"{vm_name}-dv"

    with create_dv(
        dv_name=dv_name,
        namespace=namespace.name,
        storage_class=storage_class_for_snapshot,
        url=Images.Cirros.QCOW2_IMG_GZ,
        size="1Gi",
        client=unprivileged_client,
    ) as dv:
        dv.wait_for_dv_success(timeout=TIMEOUT_10MIN)

        with create_vm_from_dv(
            vm_name=vm_name,
            dv=dv,
            start=False,
            client=unprivileged_client,
        ) as vm:
            vm.instance.spec.runStrategy = VirtualMachine.RunStrategy.HALTED
            vm.update()

            # Do not start VM - create snapshot of halted VM
            with VirtualMachineSnapshot(
                name=f"{vm_name}-snapshot",
                namespace=vm.namespace,
                vm_name=vm.name,
            ) as snapshot:
                snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
                yield vm, snapshot


@pytest.fixture()
def vm_with_multiple_snapshots(
    running_vm_with_rerun_on_failure,
):
    """
    VM with multiple snapshots created at different points.

    Yields:
        tuple: (VirtualMachine, VirtualMachineSnapshot, VirtualMachineSnapshot)
    """
    vm = running_vm_with_rerun_on_failure
    file1 = "/data/snapshot1.txt"
    file2 = "/data/snapshot2.txt"

    # Create directory
    run_ssh_commands(host=vm.ssh_exec, commands=[shlex.split("mkdir -p /data")])

    # Write first file and create first snapshot
    LOGGER.info("Creating first snapshot")
    run_ssh_commands(
        host=vm.ssh_exec,
        commands=[shlex.split(f"echo 'data1' > {file1}")],
    )

    with VirtualMachineSnapshot(
        name=f"{vm.name}-snap1",
        namespace=vm.namespace,
        vm_name=vm.name,
    ) as snap1:
        snap1.wait_ready_to_use(timeout=TIMEOUT_10MIN)

        # Write second file and create second snapshot
        LOGGER.info("Creating second snapshot")
        run_ssh_commands(
            host=vm.ssh_exec,
            commands=[shlex.split(f"echo 'data2' > {file2}")],
        )

        with VirtualMachineSnapshot(
            name=f"{vm.name}-snap2",
            namespace=vm.namespace,
            vm_name=vm.name,
        ) as snap2:
            snap2.wait_ready_to_use(timeout=TIMEOUT_10MIN)

            # Stop VM
            vm.stop(wait=True)

            yield vm, snap1, snap2


@pytest.fixture()
def snapshot_capable_storage_class(admin_client, storage_class_for_snapshot):
    """
    Get or verify snapshot-capable storage class.

    Returns:
        str: Name of storage class supporting VolumeSnapshots
    """
    return storage_class_for_snapshot
