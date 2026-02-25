# -*- coding: utf-8 -*-

"""
Pytest conftest file for CNV Storage snapshots tests
"""

import logging
import shlex
from contextlib import contextmanager

import pytest
from ocp_resources.datavolume import DataVolume
from ocp_resources.role_binding import RoleBinding
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)
from ocp_resources.virtual_machine_restore import VirtualMachineRestore
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from pyhelper_utils.shell import run_ssh_commands

from tests.storage.snapshots.constants import WINDOWS_DIRECTORY_PATH
from tests.storage.utils import (
    assert_windows_directory_existence,
    create_windows19_vm,
    create_windows_directory,
    set_permissions,
)
from utilities.constants import (
    OS_FLAVOR_RHEL,
    RHEL10_PREFERENCE,
    TIMEOUT_10MIN,
    U1_SMALL,
    UNPRIVILEGED_USER,
)
from utilities.storage import data_volume_template_with_source_ref_dict, write_file_via_ssh
from utilities.virt import VirtualMachineForTests, running_vm

LOGGER = logging.getLogger(__name__)


@pytest.fixture()
def permissions_for_dv(namespace, admin_client):
    """
    Sets DV permissions for an unprivileged client
    """
    with set_permissions(
        client=admin_client,
        role_name="datavolume-cluster-role",
        role_api_groups=[DataVolume.api_group],
        verbs=["*"],
        permissions_to_resources=["datavolumes", "datavolumes/source"],
        binding_name="role-bind-data-volume",
        namespace=namespace.name,
        subjects_kind="User",
        subjects_name=UNPRIVILEGED_USER,
        subjects_api_group=RoleBinding.api_group,
    ):
        yield


@pytest.fixture()
def windows_vm_for_snapshot(
    request,
    namespace,
    unprivileged_client,
    modern_cpu_for_migration,
    storage_class_matrix_snapshot_matrix__module__,
):
    with create_windows19_vm(
        dv_name=request.param["dv_name"],
        namespace=namespace.name,
        client=unprivileged_client,
        vm_name=request.param["vm_name"],
        cpu_model=modern_cpu_for_migration,
        storage_class=[*storage_class_matrix_snapshot_matrix__module__][0],
    ) as vm:
        yield vm


@pytest.fixture()
def snapshot_windows_directory(windows_vm_for_snapshot):
    create_windows_directory(windows_vm=windows_vm_for_snapshot, directory_path=WINDOWS_DIRECTORY_PATH)


@pytest.fixture()
def windows_snapshot(
    snapshot_windows_directory,
    windows_vm_for_snapshot,
):
    with VirtualMachineSnapshot(
        name="windows-snapshot",
        namespace=windows_vm_for_snapshot.namespace,
        vm_name=windows_vm_for_snapshot.name,
    ) as snapshot:
        yield snapshot


@pytest.fixture()
def snapshot_dirctory_removed(windows_vm_for_snapshot, windows_snapshot):
    windows_snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
    cmd = shlex.split(
        f'powershell -command "Remove-Item -Path {WINDOWS_DIRECTORY_PATH} -Recurse"',
    )
    run_ssh_commands(host=windows_vm_for_snapshot.ssh_exec, commands=cmd)
    assert_windows_directory_existence(
        expected_result=False,
        windows_vm=windows_vm_for_snapshot,
        directory_path=WINDOWS_DIRECTORY_PATH,
    )
    windows_vm_for_snapshot.stop(wait=True)


@pytest.fixture()
def file_created_during_snapshot(windows_vm_for_snapshot, windows_snapshot):
    file = f"{WINDOWS_DIRECTORY_PATH}\\file.txt"
    cmd = shlex.split(
        f'powershell -command "for($i=1; $i -le 100; $i++){{$i| Out-File -FilePath {file} -Append}}"',
    )
    run_ssh_commands(host=windows_vm_for_snapshot.ssh_exec, commands=cmd)
    windows_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
    windows_vm_for_snapshot.stop(wait=True)


@contextmanager
def _snapshot_vm_for_strategy(admin_client, namespace, run_strategy, data_source, storage_class):
    """
    Create VM with specified run strategy, start it, take snapshot, and stop it.

    Yields:
        tuple: (VirtualMachineForTests, VirtualMachineSnapshot)
    """
    with VirtualMachineForTests(
        name=f"vm-snap-{run_strategy.lower()}",
        namespace=namespace.name,
        client=admin_client,
        run_strategy=run_strategy,
        os_flavor=OS_FLAVOR_RHEL,
        vm_instance_type=VirtualMachineClusterInstancetype(client=admin_client, name=U1_SMALL),
        vm_preference=VirtualMachineClusterPreference(client=admin_client, name=RHEL10_PREFERENCE),
        data_volume_template=data_volume_template_with_source_ref_dict(
            data_source=data_source,
            storage_class=storage_class,
        ),
    ) as vm:
        running_vm(vm=vm)
        vm.stop(wait=True)
        with VirtualMachineSnapshot(
            name=f"snapshot-{vm.name}",
            namespace=vm.namespace,
            vm_name=vm.name,
            client=admin_client,
        ) as snapshot:
            snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
            yield vm, snapshot


@pytest.fixture(scope="class")
def rerun_on_failure_vm_with_snapshot(
    admin_client,
    namespace,
    rhel10_data_source_scope_session,
    snapshot_storage_class_name_scope_module,
):
    """VM with runStrategy RerunOnFailure, snapshotted and stopped."""
    with _snapshot_vm_for_strategy(
        admin_client=admin_client,
        namespace=namespace,
        run_strategy=VirtualMachine.RunStrategy.RERUNONFAILURE,
        data_source=rhel10_data_source_scope_session,
        storage_class=snapshot_storage_class_name_scope_module,
    ) as result:
        yield result


@pytest.fixture(scope="class")
def run_strategy_vm_with_snapshot(
    request,
    admin_client,
    namespace,
    rhel10_data_source_scope_session,
    snapshot_storage_class_name_scope_module,
):
    """VM with parametrized run strategy, snapshotted and stopped."""
    with _snapshot_vm_for_strategy(
        admin_client=admin_client,
        namespace=namespace,
        run_strategy=request.param,
        data_source=rhel10_data_source_scope_session,
        storage_class=snapshot_storage_class_name_scope_module,
    ) as result:
        yield result


@pytest.fixture(scope="class")
def data_integrity_restored_vm(
    admin_client,
    namespace,
    rhel10_data_source_scope_session,
    snapshot_storage_class_name_scope_module,
):
    """VM with pre-snapshot file, post-snapshot file, restored, and started.

    After restore, pre-snapshot file should exist and post-snapshot file should not.
    """
    with VirtualMachineForTests(
        name="vm-snap-data-integrity",
        namespace=namespace.name,
        client=admin_client,
        run_strategy=VirtualMachine.RunStrategy.RERUNONFAILURE,
        os_flavor=OS_FLAVOR_RHEL,
        vm_instance_type=VirtualMachineClusterInstancetype(client=admin_client, name=U1_SMALL),
        vm_preference=VirtualMachineClusterPreference(client=admin_client, name=RHEL10_PREFERENCE),
        data_volume_template=data_volume_template_with_source_ref_dict(
            data_source=rhel10_data_source_scope_session,
            storage_class=snapshot_storage_class_name_scope_module,
        ),
    ) as vm:
        running_vm(vm=vm)
        write_file_via_ssh(vm=vm, filename="original.txt", content="data-before-snapshot")
        with VirtualMachineSnapshot(
            name=f"snapshot-{vm.name}",
            namespace=vm.namespace,
            vm_name=vm.name,
            client=admin_client,
        ) as snapshot:
            snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
            write_file_via_ssh(vm=vm, filename="after.txt", content="post-snapshot")
            vm.stop(wait=True)
            with VirtualMachineRestore(
                client=admin_client,
                name=f"restore-{vm.name}",
                namespace=vm.namespace,
                vm_name=vm.name,
                snapshot_name=snapshot.name,
            ) as vm_restore:
                vm_restore.wait_restore_done(timeout=TIMEOUT_10MIN)
                running_vm(vm=vm, ssh_timeout=TIMEOUT_10MIN)
                yield vm


@pytest.fixture(scope="class")
def multiple_snapshots_vm(
    admin_client,
    namespace,
    rhel10_data_source_scope_session,
    snapshot_storage_class_name_scope_module,
):
    """VM with two snapshots taken at different data states, stopped.

    Snapshot-1 captured after writing state1.txt, snapshot-2 after writing state2.txt.
    """
    with VirtualMachineForTests(
        name="vm-snap-multi",
        namespace=namespace.name,
        client=admin_client,
        run_strategy=VirtualMachine.RunStrategy.RERUNONFAILURE,
        os_flavor=OS_FLAVOR_RHEL,
        vm_instance_type=VirtualMachineClusterInstancetype(client=admin_client, name=U1_SMALL),
        vm_preference=VirtualMachineClusterPreference(client=admin_client, name=RHEL10_PREFERENCE),
        data_volume_template=data_volume_template_with_source_ref_dict(
            data_source=rhel10_data_source_scope_session,
            storage_class=snapshot_storage_class_name_scope_module,
        ),
    ) as vm:
        running_vm(vm=vm)
        write_file_via_ssh(vm=vm, filename="state1.txt", content="first-snapshot")
        vm.stop(wait=True)
        with VirtualMachineSnapshot(
            name=f"snap-1-{vm.name}",
            namespace=vm.namespace,
            vm_name=vm.name,
            client=admin_client,
        ) as first_snapshot:
            first_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
            running_vm(vm=vm)
            write_file_via_ssh(vm=vm, filename="state2.txt", content="second-snapshot")
            vm.stop(wait=True)
            with VirtualMachineSnapshot(
                name=f"snap-2-{vm.name}",
                namespace=vm.namespace,
                vm_name=vm.name,
                client=admin_client,
            ) as second_snapshot:
                second_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
                yield vm, first_snapshot, second_snapshot
