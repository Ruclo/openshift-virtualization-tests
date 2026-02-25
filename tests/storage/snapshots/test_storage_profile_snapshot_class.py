# -*- coding: utf-8 -*-

"""
StorageProfile snapshotClass Honored for VM Snapshot Tests

STP Reference: /home/fedora/thesis/stps/5.md
Jira: https://issues.redhat.com/browse/CNV-61266

This module contains tests verifying that VM snapshots honor the snapshotClass
field defined in StorageProfile resources, rather than ignoring it and falling
back to annotation-based VolumeSnapshotClass selection.
"""

import logging
import shlex

import pytest
from ocp_resources.resource import ResourceEditor
from ocp_resources.storage_class import StorageClass
from ocp_resources.storage_profile import StorageProfile
from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference
from ocp_resources.virtual_machine_restore import VirtualMachineRestore
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from ocp_resources.volume_snapshot import VolumeSnapshot
from ocp_resources.volume_snapshot_class import VolumeSnapshotClass
from pyhelper_utils.shell import run_ssh_commands
from timeout_sampler import TimeoutSampler

from utilities.constants import (
    OS_FLAVOR_RHEL,
    RHEL10_PREFERENCE,
    TIMEOUT_1MIN,
    TIMEOUT_5SEC,
    U1_SMALL,
)
from utilities.storage import data_volume_template_with_source_ref_dict, write_file_via_ssh
from utilities.virt import VirtualMachineForTests, running_vm

LOGGER = logging.getLogger(__name__)

pytestmark = pytest.mark.usefixtures(
    "namespace",
    "skip_if_no_storage_class_for_snapshot",
)


# --- Module-scoped Fixtures ---


@pytest.fixture(scope="module")
def volume_snapshot_class_for_sc(
    admin_client,
    snapshot_storage_class_name_scope_module,
):
    """VolumeSnapshotClass matching the snapshot-capable storage class provisioner."""
    sc_provisioner = StorageClass(
        client=admin_client,
        name=snapshot_storage_class_name_scope_module,
    ).instance.get("provisioner")
    for vsc in VolumeSnapshotClass.get(client=admin_client):
        if vsc.instance.get("driver") == sc_provisioner:
            LOGGER.info(f"Found VolumeSnapshotClass '{vsc.name}' for provisioner '{sc_provisioner}'")
            return vsc
    pytest.skip(f"No VolumeSnapshotClass found for provisioner '{sc_provisioner}'")


# --- Class-scoped Fixtures ---


@pytest.fixture(scope="class")
def storage_profile_with_snapshot_class(
    admin_client,
    snapshot_storage_class_name_scope_module,
    volume_snapshot_class_for_sc,
):
    """StorageProfile patched with explicit snapshotClass pointing to a valid VolumeSnapshotClass."""
    storage_profile = StorageProfile(
        name=snapshot_storage_class_name_scope_module,
        client=admin_client,
    )
    vsc_name = volume_snapshot_class_for_sc.name
    LOGGER.info(f"Patching StorageProfile '{storage_profile.name}' with snapshotClass='{vsc_name}'")
    with ResourceEditor(patches={storage_profile: {"spec": {"snapshotClass": vsc_name}}}):
        for sample in TimeoutSampler(
            wait_timeout=TIMEOUT_1MIN,
            sleep=TIMEOUT_5SEC,
            func=lambda: storage_profile.snapshotclass == vsc_name,
        ):
            if sample:
                break
        LOGGER.info(f"StorageProfile '{storage_profile.name}' snapshotClass confirmed: '{vsc_name}'")
        yield storage_profile


# --- Function-scoped Fixtures ---


@pytest.fixture()
def snapshot_test_vm(
    admin_client,
    namespace,
    snapshot_storage_class_name_scope_module,
    rhel10_data_source_scope_session,
):
    """Running RHEL VM created with a snapshot-capable storage class."""
    with VirtualMachineForTests(
        name="vm-snapshot-class-test",
        namespace=namespace.name,
        client=admin_client,
        os_flavor=OS_FLAVOR_RHEL,
        vm_instance_type=VirtualMachineClusterInstancetype(
            client=admin_client,
            name=U1_SMALL,
        ),
        vm_preference=VirtualMachineClusterPreference(
            client=admin_client,
            name=RHEL10_PREFERENCE,
        ),
        data_volume_template=data_volume_template_with_source_ref_dict(
            data_source=rhel10_data_source_scope_session,
            storage_class=snapshot_storage_class_name_scope_module,
        ),
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.fixture()
def offline_vm_snapshot(
    admin_client,
    snapshot_test_vm,
):
    """VMSnapshot created from a stopped VM, in ready state."""
    LOGGER.info(f"Stopping VM '{snapshot_test_vm.name}' for snapshot creation")
    snapshot_test_vm.stop(wait=True)
    with VirtualMachineSnapshot(
        name=f"snapshot-{snapshot_test_vm.name}",
        namespace=snapshot_test_vm.namespace,
        vm_name=snapshot_test_vm.name,
        client=admin_client,
    ) as vm_snapshot:
        vm_snapshot.wait_snapshot_done()
        LOGGER.info(f"VMSnapshot '{vm_snapshot.name}' is ready")
        yield vm_snapshot


@pytest.fixture()
def restore_cycle_vm(
    admin_client,
    namespace,
    snapshot_storage_class_name_scope_module,
    rhel10_data_source_scope_session,
):
    """Running RHEL VM for snapshot restore cycle tests."""
    with VirtualMachineForTests(
        name="vm-restore-cycle",
        namespace=namespace.name,
        client=admin_client,
        os_flavor=OS_FLAVOR_RHEL,
        vm_instance_type=VirtualMachineClusterInstancetype(
            client=admin_client,
            name=U1_SMALL,
        ),
        vm_preference=VirtualMachineClusterPreference(
            client=admin_client,
            name=RHEL10_PREFERENCE,
        ),
        data_volume_template=data_volume_template_with_source_ref_dict(
            data_source=rhel10_data_source_scope_session,
            storage_class=snapshot_storage_class_name_scope_module,
        ),
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.fixture()
def snapshot_with_pre_file_content(
    admin_client,
    restore_cycle_vm,
):
    """VMSnapshot created after writing a pre-snapshot file to the VM."""
    LOGGER.info("Writing pre-snapshot file to VM")
    write_file_via_ssh(
        vm=restore_cycle_vm,
        filename="pre-snapshot.txt",
        content="before-snapshot",
    )
    LOGGER.info(f"Stopping VM '{restore_cycle_vm.name}' for snapshot")
    restore_cycle_vm.stop(wait=True)
    with VirtualMachineSnapshot(
        name=f"snapshot-{restore_cycle_vm.name}",
        namespace=restore_cycle_vm.namespace,
        vm_name=restore_cycle_vm.name,
        client=admin_client,
    ) as vm_snapshot:
        vm_snapshot.wait_snapshot_done()
        yield vm_snapshot


@pytest.fixture()
def restored_vm_after_snapshot(
    admin_client,
    restore_cycle_vm,
    snapshot_with_pre_file_content,
):
    """VM restored from snapshot after writing a post-snapshot file, running and SSH accessible."""
    running_vm(vm=restore_cycle_vm)
    LOGGER.info("Writing post-snapshot file to VM")
    write_file_via_ssh(
        vm=restore_cycle_vm,
        filename="post-snapshot.txt",
        content="after-snapshot",
    )
    restore_cycle_vm.stop(wait=True)
    LOGGER.info(f"Restoring VM '{restore_cycle_vm.name}' from snapshot")
    with VirtualMachineRestore(
        name=f"restore-{restore_cycle_vm.name}",
        namespace=restore_cycle_vm.namespace,
        vm_name=restore_cycle_vm.name,
        snapshot_name=snapshot_with_pre_file_content.name,
        client=admin_client,
    ) as vm_restore:
        vm_restore.wait_restore_done()
        LOGGER.info("Restore complete, starting VM")
        running_vm(vm=restore_cycle_vm)
        yield restore_cycle_vm


# --- Test Classes ---


@pytest.mark.usefixtures("storage_profile_with_snapshot_class")
class TestStorageProfileSnapshotClassHonored:
    """
    Tests for StorageProfile snapshotClass being honored during VM snapshot creation.

    Preconditions:
        - Snapshot-capable storage class available on the cluster
        - StorageProfile configured with a specific snapshotClass value
        - Running VM created using the storage class with a data volume
    """

    @pytest.mark.polarion("CNV-61266")
    def test_vm_snapshot_uses_storage_profile_snapshot_class(
        self,
        admin_client,
        namespace,
        snapshot_test_vm,
        offline_vm_snapshot,
        volume_snapshot_class_for_sc,
    ):
        """
        Test that a VM snapshot uses the snapshotClass defined in StorageProfile.

        Steps:
            1. Create a VMSnapshot from the running VM
            2. Wait for the VMSnapshot to reach ready state
            3. Retrieve the VolumeSnapshot created by the VMSnapshot
            4. Read the volumeSnapshotClassName from the VolumeSnapshot spec

        Expected:
            - VolumeSnapshot's volumeSnapshotClassName equals the snapshotClass
              configured in StorageProfile
        """
        expected_vsc_name = volume_snapshot_class_for_sc.name
        volume_snapshots = list(VolumeSnapshot.get(
            namespace=namespace.name,
            client=admin_client,
        ))
        assert volume_snapshots, "No VolumeSnapshots found in namespace after VMSnapshot creation"
        for volume_snapshot in volume_snapshots:
            actual_vsc_name = volume_snapshot.instance.spec.get("volumeSnapshotClassName")
            LOGGER.info(
                f"VolumeSnapshot '{volume_snapshot.name}' uses VolumeSnapshotClass '{actual_vsc_name}'"
            )
            assert actual_vsc_name == expected_vsc_name, (
                f"VolumeSnapshot '{volume_snapshot.name}' uses VolumeSnapshotClass '{actual_vsc_name}', "
                f"expected '{expected_vsc_name}' from StorageProfile snapshotClass"
            )

    @pytest.mark.polarion("CNV-61266")
    def test_vm_restore_succeeds_with_storage_profile_snapshot_class(
        self,
        admin_client,
        snapshot_test_vm,
        offline_vm_snapshot,
    ):
        """
        Test that a VM can be restored from a snapshot created with
        StorageProfile-specified snapshotClass.

        Preconditions:
            - VMSnapshot created from the VM using StorageProfile snapshotClass
            - VMSnapshot is in ready state
            - VM is stopped

        Steps:
            1. Create a VirtualMachineRestore from the snapshot
            2. Wait for the restore to complete
            3. Start the VM and wait for it to reach Running status

        Expected:
            - VM is "Running" and SSH accessible after restore
        """
        with VirtualMachineRestore(
            name=f"restore-{snapshot_test_vm.name}",
            namespace=snapshot_test_vm.namespace,
            vm_name=snapshot_test_vm.name,
            snapshot_name=offline_vm_snapshot.name,
            client=admin_client,
        ) as vm_restore:
            vm_restore.wait_restore_done()
            LOGGER.info(f"Restore complete, starting VM '{snapshot_test_vm.name}'")
            running_vm(vm=snapshot_test_vm)


class TestStorageProfileSnapshotClassFallback:
    """
    Tests for fallback behavior when StorageProfile has no snapshotClass set.

    Preconditions:
        - Snapshot-capable storage class available on the cluster
        - StorageProfile does NOT have snapshotClass configured
        - VolumeSnapshotClass with matching provisioner driver exists
        - Running VM created using the storage class with a data volume
    """

    @pytest.mark.polarion("CNV-61266")
    def test_vm_snapshot_falls_back_to_default_selection(
        self,
        admin_client,
        namespace,
        snapshot_test_vm,
        offline_vm_snapshot,
        volume_snapshot_class_for_sc,
    ):
        """
        Test that VM snapshot falls back to default VolumeSnapshotClass selection
        when StorageProfile has no snapshotClass configured.

        Steps:
            1. Create a VMSnapshot from the running VM
            2. Wait for the VMSnapshot to reach ready state
            3. Retrieve the VolumeSnapshot created by the VMSnapshot
            4. Read the volumeSnapshotClassName from the VolumeSnapshot spec

        Expected:
            - VolumeSnapshot's volumeSnapshotClassName equals the default
              VolumeSnapshotClass for the storage provisioner
        """
        expected_vsc_name = volume_snapshot_class_for_sc.name
        volume_snapshots = list(VolumeSnapshot.get(
            namespace=namespace.name,
            client=admin_client,
        ))
        assert volume_snapshots, "No VolumeSnapshots found in namespace after VMSnapshot creation"
        for volume_snapshot in volume_snapshots:
            actual_vsc_name = volume_snapshot.instance.spec.get("volumeSnapshotClassName")
            LOGGER.info(
                f"VolumeSnapshot '{volume_snapshot.name}' uses VolumeSnapshotClass '{actual_vsc_name}'"
            )
            assert actual_vsc_name == expected_vsc_name, (
                f"VolumeSnapshot '{volume_snapshot.name}' uses VolumeSnapshotClass '{actual_vsc_name}', "
                f"expected '{expected_vsc_name}' from default provisioner-matched selection"
            )


@pytest.mark.usefixtures("storage_profile_with_snapshot_class")
class TestSnapshotRestoreCycleWithStorageProfileSnapshotClass:
    """
    Tests for end-to-end snapshot and restore cycle verifying data integrity
    when StorageProfile snapshotClass is configured.

    Preconditions:
        - Snapshot-capable storage class available on the cluster
        - StorageProfile configured with a specific snapshotClass value
        - Running VM created using the storage class with a data volume
        - File "pre-snapshot.txt" with content "before-snapshot" written to VM
        - VMSnapshot created from the VM and in ready state
        - File "post-snapshot.txt" with content "after-snapshot" written to VM
          (after snapshot creation)
        - VM stopped, restored from the snapshot, started, running, and SSH accessible
    """

    @pytest.mark.polarion("CNV-61266")
    def test_pre_snapshot_file_preserved_after_restore(
        self,
        restored_vm_after_snapshot,
    ):
        """
        Test that files created before the snapshot are preserved after restore.

        Steps:
            1. Read file pre-snapshot.txt from the restored VM via SSH

        Expected:
            - File content equals "before-snapshot"
        """
        output = run_ssh_commands(
            host=restored_vm_after_snapshot.ssh_exec,
            commands=shlex.split("cat pre-snapshot.txt"),
        )[0].strip()
        assert output == "before-snapshot", (
            f"Pre-snapshot file content mismatch: expected 'before-snapshot', got '{output}'"
        )

    @pytest.mark.polarion("CNV-61266")
    def test_post_snapshot_file_removed_after_restore(
        self,
        restored_vm_after_snapshot,
    ):
        """
        Test that files created after the snapshot are removed after restore.

        Steps:
            1. Check if file post-snapshot.txt exists on the restored VM via SSH

        Expected:
            - File post-snapshot.txt does NOT exist
        """
        output = run_ssh_commands(
            host=restored_vm_after_snapshot.ssh_exec,
            commands=shlex.split(
                f"bash -c {shlex.quote('test -f post-snapshot.txt && echo exists || echo missing')}"
            ),
        )[0].strip()
        assert output == "missing", (
            "File post-snapshot.txt should not exist after restore, but it was found"
        )
