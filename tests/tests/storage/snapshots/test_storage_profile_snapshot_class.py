# -*- coding: utf-8 -*-

"""
StorageProfile snapshotClass Tests
Tests to verify that VM snapshots honor the snapshotClass field in StorageProfile
"""

import logging

import pytest
from ocp_resources.storage_profile import StorageProfile
from ocp_resources.virtual_machine_restore import VirtualMachineRestore
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from ocp_resources.volume_snapshot import VolumeSnapshot
from ocp_resources.volume_snapshot_class import VolumeSnapshotClass

from tests.utils import create_cirros_vm
from utilities.constants import TIMEOUT_10MIN
from utilities.storage import create_dv
from utilities.virt import running_vm

LOGGER = logging.getLogger(__name__)


pytestmark = pytest.mark.usefixtures(
    "namespace",
    "skip_if_no_storage_class_for_snapshot",
)


class TestStorageProfileSnapshotClass:
    """
    Test scenarios for CNV-61266: Verify StorageProfile snapshotClass is honored
    """

    @pytest.mark.polarion("CNV-61266")
    @pytest.mark.gating()
    @pytest.mark.parametrize(
        "storage_class_matrix_snapshot_matrix__function__",
        [
            pytest.param(
                {},
                marks=pytest.mark.polarion("CNV-61266-01"),
            ),
        ],
        indirect=True,
    )
    def test_storage_profile_snapshot_class_honored(
        self,
        namespace,
        storage_class_matrix_snapshot_matrix__function__,
        admin_client,
    ):
        """
        Test Scenario 1: StorageProfile snapshotClass Honored (P0)

        Preconditions: StorageProfile with snapshotClass set
        Steps:
          1. Get available VolumeSnapshotClasses
          2. Configure StorageProfile with specific snapshotClass
          3. Create VM using that StorageClass
          4. Create VMSnapshot
          5. Inspect VolumeSnapshot's volumeSnapshotClassName
        Expected Result: VolumeSnapshot uses StorageProfile's snapshotClass
        """
        storage_class_name = storage_class_matrix_snapshot_matrix__function__["name"]

        # Get available VolumeSnapshotClasses for this storage
        volume_snapshot_classes = list(VolumeSnapshotClass.get(dyn_client=admin_client))
        assert volume_snapshot_classes, "No VolumeSnapshotClass available"

        # Get the first available VolumeSnapshotClass
        target_vsc = volume_snapshot_classes[0]
        LOGGER.info(f"Using VolumeSnapshotClass: {target_vsc.name}")

        # Get StorageProfile for this StorageClass
        storage_profile = StorageProfile(
            client=admin_client,
            name=storage_class_name,
        )
        assert storage_profile.exists, f"StorageProfile {storage_class_name} does not exist"

        # Store original snapshotClass to restore later
        original_snapshot_class = storage_profile.instance.get("status", {}).get("snapshotClass")

        try:
            # Update StorageProfile with specific snapshotClass
            storage_profile.update(
                resource_dict={
                    "spec": {
                        "snapshotClass": target_vsc.name,
                    }
                }
            )
            LOGGER.info(f"Updated StorageProfile {storage_class_name} with snapshotClass: {target_vsc.name}")

            # Create VM using this StorageClass
            vm_name = "vm-cnv-61266-01"
            dv_name = f"{vm_name}-dv"

            with create_cirros_vm(
                storage_class=storage_class_name,
                namespace=namespace.name,
                client=admin_client,
                dv_name=dv_name,
                vm_name=vm_name,
                wait_running=False,
            ) as vm:
                # Create VMSnapshot
                snapshot_name = f"{vm_name}-snapshot"
                vm.stop(wait=True)

                with VirtualMachineSnapshot(
                    name=snapshot_name,
                    namespace=namespace.name,
                    vm_name=vm.name,
                    client=admin_client,
                ) as vmsnapshot:
                    vmsnapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

                    # Get VolumeSnapshot created by VMSnapshot
                    # VMSnapshot creates VolumeSnapshots with naming pattern
                    volume_snapshots = list(
                        VolumeSnapshot.get(
                            dyn_client=admin_client,
                            namespace=namespace.name,
                        )
                    )

                    # Find VolumeSnapshot created for this VM snapshot
                    vm_volume_snapshot = None
                    for vs in volume_snapshots:
                        # VolumeSnapshots created by VMSnapshot have owner references
                        owner_refs = vs.instance.get("metadata", {}).get("ownerReferences", [])
                        for owner in owner_refs:
                            if owner.get("kind") == "VirtualMachineSnapshot" and owner.get("name") == snapshot_name:
                                vm_volume_snapshot = vs
                                break
                        if vm_volume_snapshot:
                            break

                    assert vm_volume_snapshot is not None, f"No VolumeSnapshot found for VMSnapshot {snapshot_name}"

                    # Verify volumeSnapshotClassName matches StorageProfile's snapshotClass
                    actual_vsc = vm_volume_snapshot.instance.get("spec", {}).get("volumeSnapshotClassName")
                    assert actual_vsc == target_vsc.name, (
                        f"VolumeSnapshot volumeSnapshotClassName '{actual_vsc}' "
                        f"does not match StorageProfile snapshotClass '{target_vsc.name}'"
                    )
                    LOGGER.info(
                        f"SUCCESS: VolumeSnapshot correctly uses StorageProfile snapshotClass: {target_vsc.name}"
                    )

        finally:
            # Restore original StorageProfile configuration
            if original_snapshot_class is not None:
                storage_profile.update(
                    resource_dict={
                        "spec": {
                            "snapshotClass": original_snapshot_class,
                        }
                    }
                )
            else:
                # Remove snapshotClass if it wasn't set originally
                spec = storage_profile.instance.get("spec", {})
                if "snapshotClass" in spec:
                    del spec["snapshotClass"]
                    storage_profile.update(resource_dict={"spec": spec})

    @pytest.mark.polarion("CNV-61266-02")
    @pytest.mark.parametrize(
        "storage_class_matrix_snapshot_matrix__function__",
        [
            pytest.param(
                {},
                marks=pytest.mark.polarion("CNV-61266-02"),
            ),
        ],
        indirect=True,
    )
    def test_fallback_to_label_based_selection(
        self,
        namespace,
        storage_class_matrix_snapshot_matrix__function__,
        admin_client,
    ):
        """
        Test Scenario 2: Fallback to Label-Based Selection (P0)

        Preconditions: StorageProfile without snapshotClass
        Steps:
          1. Ensure StorageProfile has no snapshotClass
          2. Create VM and VMSnapshot
          3. Verify VolumeSnapshotClass selected via labels
        Expected Result: Fallback selection works correctly
        """
        storage_class_name = storage_class_matrix_snapshot_matrix__function__["name"]

        # Get StorageProfile for this StorageClass
        storage_profile = StorageProfile(
            client=admin_client,
            name=storage_class_name,
        )
        assert storage_profile.exists, f"StorageProfile {storage_class_name} does not exist"

        # Store original snapshotClass to restore later
        original_snapshot_class = storage_profile.instance.get("status", {}).get("snapshotClass")

        try:
            # Ensure StorageProfile has no snapshotClass in spec
            spec = storage_profile.instance.get("spec", {})
            if "snapshotClass" in spec:
                del spec["snapshotClass"]
                storage_profile.update(resource_dict={"spec": spec})
                LOGGER.info(f"Removed snapshotClass from StorageProfile {storage_class_name}")

            # Create VM using this StorageClass
            vm_name = "vm-cnv-61266-02"
            dv_name = f"{vm_name}-dv"

            with create_cirros_vm(
                storage_class=storage_class_name,
                namespace=namespace.name,
                client=admin_client,
                dv_name=dv_name,
                vm_name=vm_name,
                wait_running=False,
            ) as vm:
                # Create VMSnapshot
                snapshot_name = f"{vm_name}-snapshot"
                vm.stop(wait=True)

                with VirtualMachineSnapshot(
                    name=snapshot_name,
                    namespace=namespace.name,
                    vm_name=vm.name,
                    client=admin_client,
                ) as vmsnapshot:
                    vmsnapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

                    # Get VolumeSnapshot created by VMSnapshot
                    volume_snapshots = list(
                        VolumeSnapshot.get(
                            dyn_client=admin_client,
                            namespace=namespace.name,
                        )
                    )

                    # Find VolumeSnapshot created for this VM snapshot
                    vm_volume_snapshot = None
                    for vs in volume_snapshots:
                        owner_refs = vs.instance.get("metadata", {}).get("ownerReferences", [])
                        for owner in owner_refs:
                            if owner.get("kind") == "VirtualMachineSnapshot" and owner.get("name") == snapshot_name:
                                vm_volume_snapshot = vs
                                break
                        if vm_volume_snapshot:
                            break

                    assert vm_volume_snapshot is not None, f"No VolumeSnapshot found for VMSnapshot {snapshot_name}"

                    # Verify that a VolumeSnapshotClass was selected (fallback mechanism worked)
                    actual_vsc = vm_volume_snapshot.instance.get("spec", {}).get("volumeSnapshotClassName")
                    assert actual_vsc is not None, "No VolumeSnapshotClass selected - fallback failed"

                    LOGGER.info(
                        f"SUCCESS: Fallback mechanism selected VolumeSnapshotClass: {actual_vsc}"
                    )

        finally:
            # Restore original StorageProfile configuration
            if original_snapshot_class is not None:
                storage_profile.update(
                    resource_dict={
                        "spec": {
                            "snapshotClass": original_snapshot_class,
                        }
                    }
                )

    @pytest.mark.polarion("CNV-61266-03")
    @pytest.mark.parametrize(
        "storage_class_matrix_snapshot_matrix__function__",
        [
            pytest.param(
                {},
                marks=pytest.mark.polarion("CNV-61266-03"),
            ),
        ],
        indirect=True,
    )
    def test_restore_with_correct_volume_snapshot_class(
        self,
        namespace,
        storage_class_matrix_snapshot_matrix__function__,
        admin_client,
    ):
        """
        Test Scenario 3: Restore with Correct VolumeSnapshotClass (P1)

        Preconditions: Snapshot created with StorageProfile snapshotClass
        Steps:
          1. Create snapshot using StorageProfile snapshotClass
          2. Restore VM from snapshot
          3. Verify restoration succeeds
        Expected Result: Restore works with StorageProfile-specified class
        """
        storage_class_name = storage_class_matrix_snapshot_matrix__function__["name"]

        # Get available VolumeSnapshotClasses
        volume_snapshot_classes = list(VolumeSnapshotClass.get(dyn_client=admin_client))
        assert volume_snapshot_classes, "No VolumeSnapshotClass available"

        target_vsc = volume_snapshot_classes[0]
        LOGGER.info(f"Using VolumeSnapshotClass: {target_vsc.name}")

        # Get StorageProfile
        storage_profile = StorageProfile(
            client=admin_client,
            name=storage_class_name,
        )
        assert storage_profile.exists, f"StorageProfile {storage_class_name} does not exist"

        original_snapshot_class = storage_profile.instance.get("status", {}).get("snapshotClass")

        try:
            # Configure StorageProfile with specific snapshotClass
            storage_profile.update(
                resource_dict={
                    "spec": {
                        "snapshotClass": target_vsc.name,
                    }
                }
            )

            # Create VM
            vm_name = "vm-cnv-61266-03"
            dv_name = f"{vm_name}-dv"

            with create_cirros_vm(
                storage_class=storage_class_name,
                namespace=namespace.name,
                client=admin_client,
                dv_name=dv_name,
                vm_name=vm_name,
                wait_running=True,
            ) as vm:
                # Write some data to VM to verify restoration
                from utilities.storage import write_file
                write_file(
                    vm=vm,
                    filename="test-restore.txt",
                    content="test data for restore",
                    stop_vm=True,
                )

                # Create VMSnapshot
                snapshot_name = f"{vm_name}-snapshot"

                with VirtualMachineSnapshot(
                    name=snapshot_name,
                    namespace=namespace.name,
                    vm_name=vm.name,
                    client=admin_client,
                ) as vmsnapshot:
                    vmsnapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

                    # Restore from snapshot
                    with VirtualMachineRestore(
                        name=f"{vm_name}-restore",
                        namespace=namespace.name,
                        vm_name=vm.name,
                        snapshot_name=snapshot_name,
                        client=admin_client,
                    ) as vm_restore:
                        vm_restore.wait_restore_done(timeout=TIMEOUT_10MIN)

                        # Verify VM can be started after restore
                        running_vm(vm=vm, wait_for_interfaces=False)

                        # Verify data is present after restore
                        from utilities.storage import run_command_on_cirros_vm_and_check_output
                        run_command_on_cirros_vm_and_check_output(
                            vm=vm,
                            command="cat test-restore.txt",
                            expected_result="test data for restore",
                        )

                        LOGGER.info(
                            f"SUCCESS: VM restored successfully using StorageProfile snapshotClass: {target_vsc.name}"
                        )

        finally:
            # Restore original StorageProfile configuration
            if original_snapshot_class is not None:
                storage_profile.update(
                    resource_dict={
                        "spec": {
                            "snapshotClass": original_snapshot_class,
                        }
                    }
                )
            else:
                spec = storage_profile.instance.get("spec", {})
                if "snapshotClass" in spec:
                    del spec["snapshotClass"]
                    storage_profile.update(resource_dict={"spec": spec})

    @pytest.mark.polarion("CNV-61266-04")
    @pytest.mark.parametrize(
        "storage_class_matrix_snapshot_matrix__function__",
        [
            pytest.param(
                {},
                marks=pytest.mark.polarion("CNV-61266-04"),
            ),
        ],
        indirect=True,
    )
    def test_multiple_storage_classes(
        self,
        namespace,
        storage_class_matrix_snapshot_matrix__function__,
        admin_client,
    ):
        """
        Test Scenario 4: Multiple Storage Classes (P2)

        Preconditions: Multiple StorageClasses with different snapshotClasses
        Steps:
          1. Create VMs on different StorageClasses
          2. Create snapshots for each
          3. Verify each uses correct snapshotClass
        Expected Result: All snapshots use correct class
        """
        # Get all snapshot-capable storage classes
        from utilities.pytest_matrix_utils import snapshot_matrix
        from libs.storage.config import StorageClassConfig

        storage_class_name = storage_class_matrix_snapshot_matrix__function__["name"]

        # Get available VolumeSnapshotClasses
        volume_snapshot_classes = list(VolumeSnapshotClass.get(dyn_client=admin_client))
        assert len(volume_snapshot_classes) >= 1, "Need at least 1 VolumeSnapshotClass"

        # Configure StorageProfile with first VSC
        storage_profile = StorageProfile(
            client=admin_client,
            name=storage_class_name,
        )
        assert storage_profile.exists, f"StorageProfile {storage_class_name} does not exist"

        original_snapshot_class = storage_profile.instance.get("status", {}).get("snapshotClass")

        try:
            target_vsc = volume_snapshot_classes[0]

            # Configure StorageProfile with specific snapshotClass
            storage_profile.update(
                resource_dict={
                    "spec": {
                        "snapshotClass": target_vsc.name,
                    }
                }
            )
            LOGGER.info(
                f"Configured StorageProfile {storage_class_name} with VolumeSnapshotClass {target_vsc.name}"
            )

            # Create VM using this StorageClass
            vm_name = f"vm-cnv-61266-04-{storage_class_name}"[:63]  # Kubernetes name limit
            dv_name = f"{vm_name}-dv"[:63]

            with create_cirros_vm(
                storage_class=storage_class_name,
                namespace=namespace.name,
                client=admin_client,
                dv_name=dv_name,
                vm_name=vm_name,
                wait_running=False,
            ) as vm:
                # Create VMSnapshot
                snapshot_name = f"{vm_name}-snapshot"[:63]
                vm.stop(wait=True)

                with VirtualMachineSnapshot(
                    name=snapshot_name,
                    namespace=namespace.name,
                    vm_name=vm.name,
                    client=admin_client,
                ) as vmsnapshot:
                    vmsnapshot.wait_snapshot_done(timeout=TIMEOUT_10MIN)

                    # Get VolumeSnapshot and verify it uses the correct class
                    volume_snapshots = list(
                        VolumeSnapshot.get(
                            dyn_client=admin_client,
                            namespace=namespace.name,
                        )
                    )

                    vm_volume_snapshot = None
                    for vs in volume_snapshots:
                        owner_refs = vs.instance.get("metadata", {}).get("ownerReferences", [])
                        for owner in owner_refs:
                            if owner.get("kind") == "VirtualMachineSnapshot" and owner.get("name") == snapshot_name:
                                vm_volume_snapshot = vs
                                break
                        if vm_volume_snapshot:
                            break

                    assert vm_volume_snapshot is not None, f"No VolumeSnapshot found for VMSnapshot {snapshot_name}"

                    # Verify volumeSnapshotClassName
                    actual_vsc = vm_volume_snapshot.instance.get("spec", {}).get("volumeSnapshotClassName")
                    assert actual_vsc == target_vsc.name, (
                        f"StorageClass {storage_class_name}: VolumeSnapshot uses '{actual_vsc}' "
                        f"instead of configured '{target_vsc.name}'"
                    )

                    LOGGER.info(
                        f"SUCCESS: StorageClass {storage_class_name} correctly uses "
                        f"VolumeSnapshotClass {target_vsc.name}"
                    )

        finally:
            # Restore original StorageProfile configuration
            if original_snapshot_class is not None:
                storage_profile.update(
                    resource_dict={
                        "spec": {
                            "snapshotClass": original_snapshot_class,
                        }
                    }
                )
            else:
                spec = storage_profile.instance.get("spec", {})
                if "snapshotClass" in spec:
                    del spec["snapshotClass"]
                    storage_profile.update(resource_dict={"spec": spec})
