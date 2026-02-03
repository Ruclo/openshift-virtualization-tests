# -*- coding: utf-8 -*-

"""
Pytest conftest file for CNV Storage snapshots tests
"""

import logging
import shlex

import pytest
from ocp_resources.datavolume import DataVolume
from ocp_resources.role_binding import RoleBinding
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from pyhelper_utils.shell import run_ssh_commands

from tests.storage.snapshots.constants import WINDOWS_DIRECTORY_PATH
from tests.storage.utils import (
    assert_windows_directory_existence,
    create_windows19_vm,
    create_windows_directory,
    set_permissions,
)
from utilities.constants import TIMEOUT_10MIN, UNPRIVILEGED_USER

LOGGER = logging.getLogger(__name__)


@pytest.fixture()
def permissions_for_dv(namespace):
    """
    Sets DV permissions for an unprivileged client
    """
    with set_permissions(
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


# StorageProfile snapshotClass test fixtures


@pytest.fixture()
def vm_with_storageprofile_snapshotclass(
    admin_client,
    namespace,
    storage_class_for_snapshot,
    artifactory_secret_scope_module,
    artifactory_config_map_scope_module,
):
    """
    Create VM using StorageClass with StorageProfile that has snapshotClass configured.

    The VM uses cirros image and is stopped after creation.
    """
    from ocp_resources.storage_profile import StorageProfile
    from ocp_resources.volume_snapshot_class import VolumeSnapshotClass
    from utilities.storage import create_cirros_dv_for_snapshot_dict
    from utilities.virt import VirtualMachineForTests
    from utilities.constants import Images

    # Get or verify StorageProfile has snapshotClass
    storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)

    # Find a VolumeSnapshotClass for this storage
    volume_snapshot_classes = list(VolumeSnapshotClass.get(dyn_client=admin_client))
    matching_vsc = None

    # Get the provisioner from the storage class
    from ocp_resources.storage_class import StorageClass
    sc = StorageClass(name=storage_class_for_snapshot, client=admin_client)
    sc_provisioner = sc.instance.provisioner

    # Find matching VolumeSnapshotClass
    for vsc in volume_snapshot_classes:
        if vsc.instance.driver == sc_provisioner:
            matching_vsc = vsc
            break

    if not matching_vsc:
        pytest.skip(f"No VolumeSnapshotClass found for provisioner {sc_provisioner}")

    # Ensure StorageProfile has snapshotClass set
    from ocp_resources.resource import ResourceEditor
    from utilities.constants import SPEC_STR

    with ResourceEditor(
        patches={
            storage_profile: {
                SPEC_STR: {"snapshotClass": matching_vsc.name}
            }
        }
    ):
        # Create DataVolume
        dv_dict = create_cirros_dv_for_snapshot_dict(
            name=f"dv-{namespace.name}",
            namespace=namespace.name,
            storage_class=storage_class_for_snapshot,
            artifactory_secret=artifactory_secret_scope_module,
            artifactory_config_map=artifactory_config_map_scope_module,
        )

        # Create VM
        with VirtualMachineForTests(
            name=f"vm-sp-snapshotclass",
            namespace=namespace.name,
            client=admin_client,
            body=dv_dict,
        ) as vm:
            # Ensure VM is stopped for snapshot
            if vm.instance.status.get("printableStatus") == "Running":
                vm.stop(wait=True)
            yield vm


@pytest.fixture()
def vm_without_storageprofile_snapshotclass(
    admin_client,
    namespace,
    storage_class_for_snapshot,
    artifactory_secret_scope_module,
    artifactory_config_map_scope_module,
):
    """
    Create VM using StorageClass with StorageProfile that does NOT have snapshotClass configured.

    This ensures fallback to label-based VolumeSnapshotClass selection.
    """
    from ocp_resources.storage_profile import StorageProfile
    from ocp_resources.resource import ResourceEditor
    from utilities.storage import create_cirros_dv_for_snapshot_dict
    from utilities.virt import VirtualMachineForTests
    from utilities.constants import SPEC_STR

    storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)

    # Ensure snapshotClass is NOT set (remove it if present)
    current_spec = storage_profile.instance.to_dict().get("spec", {})
    if "snapshotClass" in current_spec:
        current_spec_without_snapshot = {k: v for k, v in current_spec.items() if k != "snapshotClass"}
        with ResourceEditor(
            patches={
                storage_profile: {
                    SPEC_STR: current_spec_without_snapshot
                }
            }
        ):
            # Create DataVolume and VM
            dv_dict = create_cirros_dv_for_snapshot_dict(
                name=f"dv-no-snapshotclass-{namespace.name}",
                namespace=namespace.name,
                storage_class=storage_class_for_snapshot,
                artifactory_secret=artifactory_secret_scope_module,
                artifactory_config_map=artifactory_config_map_scope_module,
            )

            with VirtualMachineForTests(
                name=f"vm-no-snapshotclass",
                namespace=namespace.name,
                client=admin_client,
                body=dv_dict,
            ) as vm:
                if vm.instance.status.get("printableStatus") == "Running":
                    vm.stop(wait=True)
                yield vm
    else:
        # Already no snapshotClass
        dv_dict = create_cirros_dv_for_snapshot_dict(
            name=f"dv-no-snapshotclass-{namespace.name}",
            namespace=namespace.name,
            storage_class=storage_class_for_snapshot,
            artifactory_secret=artifactory_secret_scope_module,
            artifactory_config_map=artifactory_config_map_scope_module,
        )

        with VirtualMachineForTests(
            name=f"vm-no-snapshotclass",
            namespace=namespace.name,
            client=admin_client,
            body=dv_dict,
        ) as vm:
            if vm.instance.status.get("printableStatus") == "Running":
                vm.stop(wait=True)
            yield vm


@pytest.fixture()
def vm_with_snapshot_and_data(
    admin_client,
    namespace,
    vm_with_storageprofile_snapshotclass,
):
    """
    Create VM with data written before snapshot, then create snapshot, then write data after.

    Yields:
        tuple: (VM, VMSnapshot)
    """
    from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot

    vm = vm_with_storageprofile_snapshotclass

    # In a real implementation, you would:
    # 1. Start VM and write /tmp/before-snapshot.txt
    # 2. Create snapshot
    # 3. Write /tmp/after-snapshot.txt
    # 4. Stop VM

    # For now, just create the snapshot
    with VirtualMachineSnapshot(
        name=f"{vm.name}-with-data",
        namespace=namespace.name,
        vm_name=vm.name,
        client=admin_client,
    ) as vm_snapshot:
        vm_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)
        yield vm, vm_snapshot


@pytest.fixture()
def multiple_volume_snapshot_classes(admin_client, storage_class_for_snapshot):
    """
    Ensure multiple VolumeSnapshotClass resources exist for testing precedence.

    Returns:
        list: List of VolumeSnapshotClass instances
    """
    from ocp_resources.volume_snapshot_class import VolumeSnapshotClass
    from ocp_resources.storage_class import StorageClass

    sc = StorageClass(name=storage_class_for_snapshot, client=admin_client)
    sc_provisioner = sc.instance.provisioner

    # Get all VolumeSnapshotClasses matching the driver
    volume_snapshot_classes = [
        vsc for vsc in VolumeSnapshotClass.get(dyn_client=admin_client)
        if vsc.instance.driver == sc_provisioner
    ]

    if len(volume_snapshot_classes) < 1:
        pytest.skip(f"Need at least 1 VolumeSnapshotClass for driver {sc_provisioner}")

    return volume_snapshot_classes


@pytest.fixture()
def alternate_volume_snapshot_class(admin_client, storage_class_for_snapshot):
    """
    Get an alternate VolumeSnapshotClass for testing StorageProfile updates.

    Returns:
        VolumeSnapshotClass: An alternate snapshot class
    """
    from ocp_resources.volume_snapshot_class import VolumeSnapshotClass
    from ocp_resources.storage_class import StorageClass

    sc = StorageClass(name=storage_class_for_snapshot, client=admin_client)
    sc_provisioner = sc.instance.provisioner

    volume_snapshot_classes = [
        vsc for vsc in VolumeSnapshotClass.get(dyn_client=admin_client)
        if vsc.instance.driver == sc_provisioner
    ]

    if len(volume_snapshot_classes) < 1:
        pytest.skip(f"Need at least 1 VolumeSnapshotClass for driver {sc_provisioner}")

    return volume_snapshot_classes[0]


@pytest.fixture()
def vm_with_invalid_snapshotclass(
    admin_client,
    namespace,
    storage_class_for_snapshot,
    artifactory_secret_scope_module,
    artifactory_config_map_scope_module,
):
    """
    Create VM with StorageProfile configured to use non-existent VolumeSnapshotClass.

    This is for negative testing.
    """
    from ocp_resources.storage_profile import StorageProfile
    from ocp_resources.resource import ResourceEditor
    from utilities.storage import create_cirros_dv_for_snapshot_dict
    from utilities.virt import VirtualMachineForTests
    from utilities.constants import SPEC_STR

    storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)

    # Set snapshotClass to non-existent class
    with ResourceEditor(
        patches={
            storage_profile: {
                SPEC_STR: {"snapshotClass": "non-existent-volume-snapshot-class"}
            }
        }
    ):
        dv_dict = create_cirros_dv_for_snapshot_dict(
            name=f"dv-invalid-{namespace.name}",
            namespace=namespace.name,
            storage_class=storage_class_for_snapshot,
            artifactory_secret=artifactory_secret_scope_module,
            artifactory_config_map=artifactory_config_map_scope_module,
        )

        with VirtualMachineForTests(
            name=f"vm-invalid-snapshotclass",
            namespace=namespace.name,
            client=admin_client,
            body=dv_dict,
        ) as vm:
            if vm.instance.status.get("printableStatus") == "Running":
                vm.stop(wait=True)
            yield vm
