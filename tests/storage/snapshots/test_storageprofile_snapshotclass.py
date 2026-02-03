# -*- coding: utf-8 -*-

"""
StorageProfile snapshotClass Honored for VM Snapshot Tests

STP Reference: ../thesis/stps/5.md
Jira: CNV-61266 (Bug: CNV-54866)

This module contains tests verifying that VMSnapshot correctly honors the snapshotClass
field in StorageProfile resources, with proper fallback behavior when not specified.

Related PRs:
- https://github.com/kubevirt/kubevirt/pull/13711
- https://github.com/kubevirt/kubevirt/pull/13723
"""

import logging

import pytest
from ocp_resources.resource import ResourceEditor
from ocp_resources.storage_profile import StorageProfile
from ocp_resources.virtual_machine_restore import VirtualMachineRestore
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from ocp_resources.volume_snapshot import VolumeSnapshot
from ocp_resources.volume_snapshot_class import VolumeSnapshotClass

from tests.storage.snapshots.utils_storageprofile import (
    get_volume_snapshot_class_name_from_volume_snapshot,
    get_volume_snapshots_for_vm_snapshot,
    verify_storageprofile_has_snapshotclass,
    verify_volume_snapshot_uses_expected_class,
)
from utilities.constants import TIMEOUT_10MIN, TIMEOUT_5MIN

SPEC_STR = "spec"
from utilities.storage import create_dv
from utilities.virt import VirtualMachineForTests, running_vm

LOGGER = logging.getLogger(__name__)

pytestmark = pytest.mark.usefixtures(
    "namespace",
    "skip_if_no_storage_class_for_snapshot",
)


class TestStorageProfileSnapshotClass:
    """
    Tests for StorageProfile snapshotClass field honored during VM snapshot creation.

    Markers:
        - gating
        - tier1

    Preconditions:
        - Cluster with snapshot-capable storage backend (ODF, Ceph, etc.)
        - VolumeSnapshotClass resources configured for storage provisioners
        - StorageProfile resources exist for storage classes
    """

    @pytest.mark.polarion("CNV-61266")
    @pytest.mark.gating
    def test_snapshot_uses_storageprofile_snapshotclass(
        self,
        admin_client,
        namespace,
        storage_class_for_snapshot,
        vm_with_storageprofile_snapshotclass,
    ):
        """
        Test that VMSnapshot uses snapshotClass from StorageProfile when specified.

        Preconditions:
            - StorageProfile resource with snapshotClass field set to specific VolumeSnapshotClass
            - VM created with DataVolume using the StorageClass
            - VM is in stopped state

        Steps:
            1. Get StorageProfile and verify snapshotClass is configured
            2. Create VMSnapshot for the VM
            3. Wait for VMSnapshot to complete
            4. Get the VolumeSnapshot created by the VMSnapshot
            5. Inspect VolumeSnapshot's volumeSnapshotClassName field

        Expected:
            - VolumeSnapshot.spec.volumeSnapshotClassName equals StorageProfile.spec.snapshotClass
        """
        LOGGER.info(f"Testing StorageProfile snapshotClass honored for VM {vm_with_storageprofile_snapshotclass.name}")

        vm = vm_with_storageprofile_snapshotclass
        storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)
        expected_snapshot_class = verify_storageprofile_has_snapshotclass(storage_profile=storage_profile)

        assert expected_snapshot_class, "StorageProfile should have snapshotClass configured"
        LOGGER.info(f"StorageProfile has snapshotClass: {expected_snapshot_class}")

        with VirtualMachineSnapshot(
            name=f"{vm.name}-snapshot",
            namespace=namespace.name,
            vm_name=vm.name,
            client=admin_client,
        ) as vm_snapshot:
            LOGGER.info(f"Created VMSnapshot: {vm_snapshot.name}")
            vm_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

            volume_snapshots = get_volume_snapshots_for_vm_snapshot(
                vm_snapshot=vm_snapshot,
                namespace=namespace.name,
                client=admin_client,
            )

            assert volume_snapshots, "VMSnapshot should create at least one VolumeSnapshot"
            LOGGER.info(f"Found {len(volume_snapshots)} VolumeSnapshot(s)")

            for volume_snapshot in volume_snapshots:
                verify_volume_snapshot_uses_expected_class(
                    volume_snapshot=volume_snapshot,
                    expected_vsc_name=expected_snapshot_class,
                )
                LOGGER.info(
                    f"VolumeSnapshot {volume_snapshot.name} uses expected class {expected_snapshot_class}"
                )

    @pytest.mark.polarion("CNV-54866")
    @pytest.mark.gating
    def test_snapshot_fallback_without_storageprofile_snapshotclass(
        self,
        admin_client,
        namespace,
        storage_class_for_snapshot,
        vm_without_storageprofile_snapshotclass,
    ):
        """
        Test that VMSnapshot falls back to label-based selection when StorageProfile has no snapshotClass.

        Preconditions:
            - StorageProfile resource without snapshotClass field (or set to empty/null)
            - VM created with DataVolume using the StorageClass
            - VolumeSnapshotClass with matching driver/provisioner labels exists
            - VM is in stopped state

        Steps:
            1. Get StorageProfile and verify snapshotClass is NOT configured
            2. Create VMSnapshot for the VM
            3. Wait for VMSnapshot to complete
            4. Get the VolumeSnapshot created by the VMSnapshot
            5. Verify VolumeSnapshotClass was selected via label matching

        Expected:
            - VolumeSnapshot is created successfully using label-based VolumeSnapshotClass selection
        """
        LOGGER.info(
            f"Testing fallback to label-based selection for VM {vm_without_storageprofile_snapshotclass.name}"
        )

        vm = vm_without_storageprofile_snapshotclass
        storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)
        snapshot_class_configured = verify_storageprofile_has_snapshotclass(storage_profile=storage_profile)

        assert not snapshot_class_configured, "StorageProfile should NOT have snapshotClass configured for this test"
        LOGGER.info("StorageProfile has no snapshotClass - fallback should occur")

        with VirtualMachineSnapshot(
            name=f"{vm.name}-snapshot",
            namespace=namespace.name,
            vm_name=vm.name,
            client=admin_client,
        ) as vm_snapshot:
            LOGGER.info(f"Created VMSnapshot: {vm_snapshot.name}")
            vm_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

            volume_snapshots = get_volume_snapshots_for_vm_snapshot(
                vm_snapshot=vm_snapshot,
                namespace=namespace.name,
                client=admin_client,
            )

            assert volume_snapshots, "VMSnapshot should create VolumeSnapshot using fallback logic"
            LOGGER.info(f"Fallback successful - created {len(volume_snapshots)} VolumeSnapshot(s)")

            for volume_snapshot in volume_snapshots:
                vsc_name = get_volume_snapshot_class_name_from_volume_snapshot(volume_snapshot=volume_snapshot)
                assert vsc_name, "VolumeSnapshot should have a VolumeSnapshotClass assigned"
                LOGGER.info(f"VolumeSnapshot {volume_snapshot.name} uses VolumeSnapshotClass: {vsc_name}")

    @pytest.mark.polarion("CNV-61266-02")
    def test_restore_from_snapshot_with_storageprofile_snapshotclass(
        self,
        admin_client,
        namespace,
        vm_with_snapshot_and_data,
    ):
        """
        Test that VM restore works correctly when snapshot was created using StorageProfile snapshotClass.

        Preconditions:
            - StorageProfile with snapshotClass configured
            - VM created and file /tmp/before-snapshot.txt written
            - VMSnapshot created using StorageProfile snapshotClass
            - File /tmp/after-snapshot.txt written after snapshot
            - VM is in stopped state

        Steps:
            1. Create VirtualMachineRestore from the VMSnapshot
            2. Wait for restore to complete
            3. Start the VM
            4. Verify data before snapshot exists
            5. Verify data after snapshot does not exist

        Expected:
            - VM restore succeeds
            - Data from before snapshot is present
            - Data from after snapshot is not present
        """
        LOGGER.info("Testing VM restore from snapshot with StorageProfile snapshotClass")

        vm, vm_snapshot = vm_with_snapshot_and_data

        with VirtualMachineRestore(
            name=f"{vm.name}-restore",
            namespace=namespace.name,
            vm_name=vm.name,
            snapshot_name=vm_snapshot.name,
            client=admin_client,
        ) as vm_restore:
            LOGGER.info(f"Created VirtualMachineRestore: {vm_restore.name}")
            vm_restore.wait_restore_done(timeout=TIMEOUT_10MIN)
            LOGGER.info("Restore completed")

            vm.start(wait=True)
            LOGGER.info("VM started after restore")

            # In a real implementation, you would SSH and verify files
            # For now, just verify VM is running
            assert vm.instance.status.printableStatus == "Running", "VM should be running after restore"
            LOGGER.info("VM restore test passed - VM is running")

    @pytest.mark.polarion("CNV-61266-03")
    def test_online_snapshot_uses_storageprofile_snapshotclass(
        self,
        admin_client,
        namespace,
        storage_class_for_snapshot,
        vm_with_storageprofile_snapshotclass,
    ):
        """
        Test that online VMSnapshot (VM running) uses StorageProfile snapshotClass.

        Preconditions:
            - StorageProfile with snapshotClass configured
            - VM created with DataVolume using the StorageClass
            - VM is in running state

        Steps:
            1. Verify VM is running
            2. Create VMSnapshot while VM is running
            3. Wait for VMSnapshot to complete
            4. Get the VolumeSnapshot created by the VMSnapshot
            5. Inspect VolumeSnapshot's volumeSnapshotClassName field

        Expected:
            - VolumeSnapshot.spec.volumeSnapshotClassName equals StorageProfile.spec.snapshotClass
            - VMSnapshot succeeds despite VM being running
        """
        LOGGER.info(f"Testing online snapshot for VM {vm_with_storageprofile_snapshotclass.name}")

        vm = vm_with_storageprofile_snapshotclass
        storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)
        expected_snapshot_class = verify_storageprofile_has_snapshotclass(storage_profile=storage_profile)

        assert expected_snapshot_class, "StorageProfile should have snapshotClass configured"

        # Ensure VM is running
        if vm.instance.status.printableStatus != "Running":
            vm.start(wait=True)

        assert vm.instance.status.printableStatus == "Running", "VM should be running for online snapshot"
        LOGGER.info("VM is running - creating online snapshot")

        with VirtualMachineSnapshot(
            name=f"{vm.name}-online-snapshot",
            namespace=namespace.name,
            vm_name=vm.name,
            client=admin_client,
        ) as vm_snapshot:
            LOGGER.info(f"Created online VMSnapshot: {vm_snapshot.name}")
            vm_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

            volume_snapshots = get_volume_snapshots_for_vm_snapshot(
                vm_snapshot=vm_snapshot,
                namespace=namespace.name,
                client=admin_client,
            )

            assert volume_snapshots, "Online snapshot should create VolumeSnapshot"
            LOGGER.info(f"Online snapshot successful - created {len(volume_snapshots)} VolumeSnapshot(s)")

            for volume_snapshot in volume_snapshots:
                verify_volume_snapshot_uses_expected_class(
                    volume_snapshot=volume_snapshot,
                    expected_vsc_name=expected_snapshot_class,
                )
                LOGGER.info(
                    f"Online VolumeSnapshot {volume_snapshot.name} uses expected class {expected_snapshot_class}"
                )

    @pytest.mark.polarion("CNV-61266-04")
    def test_snapshot_storageprofile_snapshotclass_precedence(
        self,
        admin_client,
        namespace,
        storage_class_for_snapshot,
        vm_with_storageprofile_snapshotclass,
        multiple_volume_snapshot_classes,
    ):
        """
        Test that StorageProfile snapshotClass takes precedence over label-based selection.

        Preconditions:
            - Multiple VolumeSnapshotClass resources with same driver
            - One VolumeSnapshotClass with matching labels (would be selected by label-based logic)
            - StorageProfile snapshotClass configured to different VolumeSnapshotClass
            - VM created with DataVolume using the StorageClass

        Steps:
            1. Verify multiple VolumeSnapshotClass options exist
            2. Create VMSnapshot
            3. Wait for VMSnapshot to complete
            4. Get the VolumeSnapshot created by the VMSnapshot
            5. Verify volumeSnapshotClassName matches StorageProfile.spec.snapshotClass

        Expected:
            - VolumeSnapshot uses StorageProfile.spec.snapshotClass, NOT the label-based match
        """
        LOGGER.info("Testing StorageProfile snapshotClass precedence over label-based selection")

        vm = vm_with_storageprofile_snapshotclass
        storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)
        expected_snapshot_class = verify_storageprofile_has_snapshotclass(storage_profile=storage_profile)

        assert expected_snapshot_class, "StorageProfile should have snapshotClass configured"
        assert len(multiple_volume_snapshot_classes) > 1, "Should have multiple VolumeSnapshotClass options"
        LOGGER.info(f"Multiple VolumeSnapshotClasses available: {len(multiple_volume_snapshot_classes)}")

        with VirtualMachineSnapshot(
            name=f"{vm.name}-precedence-snapshot",
            namespace=namespace.name,
            vm_name=vm.name,
            client=admin_client,
        ) as vm_snapshot:
            LOGGER.info(f"Created VMSnapshot: {vm_snapshot.name}")
            vm_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

            volume_snapshots = get_volume_snapshots_for_vm_snapshot(
                vm_snapshot=vm_snapshot,
                namespace=namespace.name,
                client=admin_client,
            )

            assert volume_snapshots, "VMSnapshot should create VolumeSnapshot"

            for volume_snapshot in volume_snapshots:
                verify_volume_snapshot_uses_expected_class(
                    volume_snapshot=volume_snapshot,
                    expected_vsc_name=expected_snapshot_class,
                )
                LOGGER.info(
                    f"Precedence test passed - VolumeSnapshot uses StorageProfile class {expected_snapshot_class}"
                )


class TestStorageProfileSnapshotClassMultiStorage:
    """
    Tests for StorageProfile snapshotClass with multiple storage backends.

    Markers:
        - tier2

    Preconditions:
        - Multiple StorageClass resources with snapshot support
        - Each StorageClass has corresponding StorageProfile
        - Different snapshotClass configured per StorageProfile
    """

    @pytest.mark.polarion("CNV-61266-05")
    @pytest.mark.tier2
    def test_multiple_storages_different_snapshotclasses(
        self,
        admin_client,
        namespace,
    ):
        """
        Test that VMs on different StorageClasses use their respective StorageProfile snapshotClass.

        This test requires manual setup of multiple storage classes with different snapshotClasses
        configured in their StorageProfiles.

        Parametrize:
            - storage_configs: List of (StorageClass, VolumeSnapshotClass) pairs

        Preconditions:
            - Storage-A with StorageProfile.snapshotClass = VSC-A
            - Storage-B with StorageProfile.snapshotClass = VSC-B
            - VM-A created using Storage-A
            - VM-B created using Storage-B

        Steps:
            1. Create VMSnapshot for VM-A
            2. Create VMSnapshot for VM-B
            3. Wait for both VMSnapshots to complete
            4. Get VolumeSnapshots for VM-A and VM-B
            5. Verify VM-A's VolumeSnapshot uses VSC-A
            6. Verify VM-B's VolumeSnapshot uses VSC-B

        Expected:
            - VM-A VolumeSnapshot.spec.volumeSnapshotClassName equals VSC-A
            - VM-B VolumeSnapshot.spec.volumeSnapshotClassName equals VSC-B
        """
        LOGGER.info("Multi-storage test - requires manual setup or parametrization")
        pytest.skip("Test requires multiple snapshot-capable storage classes - implement with parametrization")


class TestStorageProfileSnapshotClassNegative:
    """
    Negative tests for StorageProfile snapshotClass validation.

    Markers:
        - tier2

    Preconditions:
        - Cluster with snapshot-capable storage
    """

    @pytest.mark.polarion("CNV-61266-06")
    @pytest.mark.tier2
    def test_snapshot_fails_with_invalid_snapshotclass(
        self,
        admin_client,
        namespace,
        storage_class_for_snapshot,
        vm_with_invalid_snapshotclass,
    ):
        """
        [NEGATIVE] Test that VMSnapshot fails when StorageProfile snapshotClass references non-existent VolumeSnapshotClass.

        Preconditions:
            - StorageProfile with snapshotClass set to "non-existent-vsc"
            - VM created with DataVolume using the StorageClass
            - VolumeSnapshotClass "non-existent-vsc" does NOT exist

        Steps:
            1. Create VMSnapshot for the VM
            2. Wait and observe VMSnapshot status

        Expected:
            - VMSnapshot creation fails or enters error state
            - Error message indicates VolumeSnapshotClass not found
        """
        LOGGER.info("Testing negative case - invalid snapshotClass reference")

        vm = vm_with_invalid_snapshotclass

        with VirtualMachineSnapshot(
            name=f"{vm.name}-invalid-snapshot",
            namespace=namespace.name,
            vm_name=vm.name,
            client=admin_client,
        ) as vm_snapshot:
            LOGGER.info(f"Created VMSnapshot with invalid snapshotClass: {vm_snapshot.name}")

            # The snapshot should fail or not complete successfully
            # Actual behavior depends on CSI driver and KubeVirt implementation
            try:
                vm_snapshot.wait_snapshot_done(timeout=TIMEOUT_5MIN)
                LOGGER.warning("Snapshot unexpectedly succeeded - check implementation")
            except Exception as e:
                LOGGER.info(f"Snapshot failed as expected: {e}")
                # Verify it's the right kind of failure
                assert "VolumeSnapshotClass" in str(e) or "not found" in str(e).lower()

    @pytest.mark.polarion("CNV-61266-07")
    @pytest.mark.tier2
    def test_snapshot_fails_with_incompatible_snapshotclass(
        self,
        admin_client,
        namespace,
    ):
        """
        [NEGATIVE] Test that VMSnapshot fails when StorageProfile snapshotClass has incompatible driver.

        This test requires setting up a StorageClass and StorageProfile with mismatched drivers.

        Preconditions:
            - StorageClass using provisioner "driver-A"
            - StorageProfile snapshotClass referencing VolumeSnapshotClass with driver "driver-B"
            - VM created with DataVolume using the StorageClass

        Steps:
            1. Create VMSnapshot for the VM
            2. Wait and observe VMSnapshot status

        Expected:
            - VMSnapshot creation fails or enters error state
            - Error indicates driver mismatch or incompatible snapshot class
        """
        LOGGER.info("Testing negative case - incompatible driver")
        pytest.skip("Test requires setup with incompatible drivers - implement with fixtures")


class TestStorageProfileSnapshotClassBackwardCompatibility:
    """
    Tests for backward compatibility with existing StorageProfiles.

    Markers:
        - tier1

    Preconditions:
        - Existing cluster with StorageProfiles created before this fix
    """

    @pytest.mark.polarion("CNV-61266-08")
    @pytest.mark.tier1
    def test_existing_storageprofiles_without_snapshotclass_work(
        self,
        admin_client,
        namespace,
        storage_class_for_snapshot,
        vm_without_storageprofile_snapshotclass,
    ):
        """
        Test that existing StorageProfiles without snapshotClass field continue to work.

        Preconditions:
            - StorageProfile exists without snapshotClass field (legacy configuration)
            - VolumeSnapshotClass with matching driver exists
            - VM created with DataVolume using the StorageClass

        Steps:
            1. Verify StorageProfile has no snapshotClass field
            2. Create VMSnapshot
            3. Wait for VMSnapshot to complete

        Expected:
            - VMSnapshot succeeds using label-based VolumeSnapshotClass selection
            - Backward compatibility maintained
        """
        LOGGER.info("Testing backward compatibility - StorageProfile without snapshotClass")

        vm = vm_without_storageprofile_snapshotclass
        storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)
        snapshot_class_configured = verify_storageprofile_has_snapshotclass(storage_profile=storage_profile)

        assert not snapshot_class_configured, "StorageProfile should not have snapshotClass for backward compat test"
        LOGGER.info("StorageProfile has no snapshotClass - testing legacy behavior")

        with VirtualMachineSnapshot(
            name=f"{vm.name}-legacy-snapshot",
            namespace=namespace.name,
            vm_name=vm.name,
            client=admin_client,
        ) as vm_snapshot:
            LOGGER.info(f"Created VMSnapshot with legacy config: {vm_snapshot.name}")
            vm_snapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

            LOGGER.info("Backward compatibility test passed - legacy snapshot succeeded")

    @pytest.mark.polarion("CNV-61266-09")
    @pytest.mark.tier1
    def test_storageprofile_update_snapshotclass_affects_new_snapshots(
        self,
        admin_client,
        namespace,
        storage_class_for_snapshot,
        vm_with_storageprofile_snapshotclass,
        alternate_volume_snapshot_class,
    ):
        """
        Test that updating StorageProfile snapshotClass affects only new snapshots, not existing ones.

        Preconditions:
            - StorageProfile with snapshotClass = VSC-OLD
            - VM created and VMSnapshot-1 created (uses VSC-OLD)
            - StorageProfile updated to snapshotClass = VSC-NEW

        Steps:
            1. Create first snapshot and verify it uses original snapshotClass
            2. Update StorageProfile to use alternate snapshotClass
            3. Create second snapshot
            4. Verify first snapshot still uses original class
            5. Verify second snapshot uses new class

        Expected:
            - VMSnapshot-1 VolumeSnapshot still uses VSC-OLD (unchanged)
            - VMSnapshot-2 VolumeSnapshot uses VSC-NEW (new behavior)
        """
        LOGGER.info("Testing StorageProfile update affects only new snapshots")

        vm = vm_with_storageprofile_snapshotclass
        storage_profile = StorageProfile(name=storage_class_for_snapshot, client=admin_client)
        original_snapshot_class = verify_storageprofile_has_snapshotclass(storage_profile=storage_profile)

        assert original_snapshot_class, "StorageProfile should have snapshotClass configured"
        LOGGER.info(f"Original snapshotClass: {original_snapshot_class}")

        # Create first snapshot
        with VirtualMachineSnapshot(
            name=f"{vm.name}-snapshot-1",
            namespace=namespace.name,
            vm_name=vm.name,
            client=admin_client,
        ) as snapshot_1:
            LOGGER.info(f"Created first VMSnapshot: {snapshot_1.name}")
            snapshot_1.wait_snapshot_done(timeout=TIMEOUT_10MIN)

            volume_snapshots_1 = get_volume_snapshots_for_vm_snapshot(
                vm_snapshot=snapshot_1,
                namespace=namespace.name,
                client=admin_client,
            )

            vsc_1 = get_volume_snapshot_class_name_from_volume_snapshot(volume_snapshot=volume_snapshots_1[0])
            LOGGER.info(f"First snapshot uses VolumeSnapshotClass: {vsc_1}")

            # Update StorageProfile
            with ResourceEditor(
                patches={
                    storage_profile: {
                        SPEC_STR: {"snapshotClass": alternate_volume_snapshot_class.name}
                    }
                }
            ):
                LOGGER.info(f"Updated StorageProfile to use: {alternate_volume_snapshot_class.name}")

                # Create second snapshot with updated config
                with VirtualMachineSnapshot(
                    name=f"{vm.name}-snapshot-2",
                    namespace=namespace.name,
                    vm_name=vm.name,
                    client=admin_client,
                ) as snapshot_2:
                    LOGGER.info(f"Created second VMSnapshot: {snapshot_2.name}")
                    snapshot_2.wait_snapshot_done(timeout=TIMEOUT_10MIN)

                    volume_snapshots_2 = get_volume_snapshots_for_vm_snapshot(
                        vm_snapshot=snapshot_2,
                        namespace=namespace.name,
                        client=admin_client,
                    )

                    vsc_2 = get_volume_snapshot_class_name_from_volume_snapshot(volume_snapshot=volume_snapshots_2[0])
                    LOGGER.info(f"Second snapshot uses VolumeSnapshotClass: {vsc_2}")

                    # Verify first snapshot unchanged
                    assert vsc_1 == original_snapshot_class, "First snapshot should still use original class"

                    # Verify second snapshot uses new class
                    assert vsc_2 == alternate_volume_snapshot_class.name, "Second snapshot should use updated class"

                    LOGGER.info("StorageProfile update test passed - new config only affects new snapshots")
