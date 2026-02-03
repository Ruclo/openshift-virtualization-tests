# -*- coding: utf-8 -*-

"""
Utility functions for StorageProfile snapshotClass testing.
"""

from typing import List, Optional

from ocp_resources.storage_profile import StorageProfile
from ocp_resources.volume_snapshot import VolumeSnapshot
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot


def get_volume_snapshot_class_name_from_volume_snapshot(volume_snapshot: VolumeSnapshot) -> Optional[str]:
    """
    Extract VolumeSnapshotClass name from VolumeSnapshot resource.

    Args:
        volume_snapshot: VolumeSnapshot resource instance

    Returns:
        str: VolumeSnapshotClass name used by the snapshot, or None if not set
    """
    return volume_snapshot.instance.spec.get("volumeSnapshotClassName")


def verify_storageprofile_has_snapshotclass(storage_profile: StorageProfile) -> Optional[str]:
    """
    Verify that StorageProfile has snapshotClass field configured.

    Args:
        storage_profile: StorageProfile resource instance

    Returns:
        str: The snapshotClass value if configured, None otherwise
    """
    spec = storage_profile.instance.spec
    if spec:
        return spec.get("snapshotClass")
    return None


def get_volume_snapshots_for_vm_snapshot(
    vm_snapshot: VirtualMachineSnapshot,
    namespace: str,
    client,
) -> List[VolumeSnapshot]:
    """
    Get all VolumeSnapshot resources created by a VMSnapshot.

    Args:
        vm_snapshot: VirtualMachineSnapshot instance
        namespace: Namespace name
        client: Kubernetes dynamic client

    Returns:
        list: List of VolumeSnapshot instances
    """
    volume_snapshots = []

    # VMSnapshot creates VolumeSnapshots with labels/owner references
    # Get the VolumeSnapshot content from VMSnapshot status
    if vm_snapshot.instance.status and vm_snapshot.instance.status.get("volumeSnapshotStatus"):
        for vs_status in vm_snapshot.instance.status.volumeSnapshotStatus:
            vs_name = vs_status.get("volumeSnapshotName")
            if vs_name:
                volume_snapshot = VolumeSnapshot(
                    name=vs_name,
                    namespace=namespace,
                    client=client,
                )
                if volume_snapshot.exists:
                    volume_snapshots.append(volume_snapshot)

    return volume_snapshots


def verify_volume_snapshot_uses_expected_class(
    volume_snapshot: VolumeSnapshot,
    expected_vsc_name: str,
) -> None:
    """
    Verify that VolumeSnapshot uses the expected VolumeSnapshotClass.

    Args:
        volume_snapshot: VolumeSnapshot instance
        expected_vsc_name: Expected VolumeSnapshotClass name

    Raises:
        AssertionError: If VolumeSnapshotClass does not match expected
    """
    actual_vsc_name = get_volume_snapshot_class_name_from_volume_snapshot(volume_snapshot)

    assert actual_vsc_name == expected_vsc_name, (
        f"VolumeSnapshot {volume_snapshot.name} uses VolumeSnapshotClass '{actual_vsc_name}', "
        f"expected '{expected_vsc_name}'"
    )
