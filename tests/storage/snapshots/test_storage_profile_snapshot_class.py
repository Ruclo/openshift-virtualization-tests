# -*- coding: utf-8 -*-

"""
StorageProfile snapshotClass Tests

Tests to verify that VMSnapshot honors StorageProfile snapshotClass setting
when selecting VolumeSnapshotClass for VM snapshots.

Jira: CNV-61266, CNV-54866
"""

import logging

import pytest
from ocp_resources.resource import ResourceEditor
from ocp_resources.storage_profile import StorageProfile
from ocp_resources.virtual_machine_restore import VirtualMachineRestore
from ocp_resources.virtual_machine_snapshot import VirtualMachineSnapshot
from ocp_resources.volume_snapshot import VolumeSnapshot
from ocp_resources.volume_snapshot_class import VolumeSnapshotClass

from tests.utils import create_cirros_vm
from utilities.constants import TIMEOUT_10MIN, Images
from utilities.storage import is_snapshot_supported_by_sc

LOGGER = logging.getLogger(__name__)


pytestmark = pytest.mark.usefixtures(
    "namespace",
    "skip_if_no_storage_class_for_snapshot",
)


@pytest.fixture()
def volume_snapshot_classes(admin_client):
    """Get all VolumeSnapshotClasses in the cluster."""
    return list(VolumeSnapshotClass.get(dyn_client=admin_client))


@pytest.fixture()
def storage_profile_with_snapshot_class(
    admin_client,
    storage_class_for_snapshot,
    volume_snapshot_classes,
):
    """
    Configure StorageProfile with a specific snapshotClass.

    Finds a compatible VolumeSnapshotClass and sets it in the StorageProfile.
    Restores original configuration after test.
    """
    if not storage_class_for_snapshot:
        pytest.skip("No storage class supports snapshots")

    storage_profile = StorageProfile(client=admin_client, name=storage_class_for_snapshot)
    original_spec = storage_profile.instance.get("spec", {})
    original_snapshot_class = original_spec.get("snapshotClass")

    # Find compatible VolumeSnapshotClass for this storage class provisioner
    from ocp_resources.storage_class import StorageClass

    sc_provisioner = StorageClass(client=admin_client, name=storage_class_for_snapshot).instance.provisioner
    compatible_vsc = None

    for vsc in volume_snapshot_classes:
        if vsc.instance.driver == sc_provisioner:
            compatible_vsc = vsc.name
            LOGGER.info(
                f"Found compatible VolumeSnapshotClass '{compatible_vsc}' for StorageClass '{storage_class_for_snapshot}'"
            )
            break

    if not compatible_vsc:
        pytest.skip(f"No compatible VolumeSnapshotClass found for StorageClass '{storage_class_for_snapshot}'")

    # Set snapshotClass in StorageProfile spec
    with ResourceEditor(patches={storage_profile: {"spec": {"snapshotClass": compatible_vsc}}}):
        storage_profile.wait_for_status(status=ResourceEditor.Status.UPDATED, timeout=TIMEOUT_10MIN)
        LOGGER.info(f"Set StorageProfile '{storage_class_for_snapshot}' spec.snapshotClass to '{compatible_vsc}'")
        yield {
            "storage_class": storage_class_for_snapshot,
            "snapshot_class": compatible_vsc,
            "storage_profile": storage_profile,
        }

    # Cleanup is handled by ResourceEditor context manager
    LOGGER.info(
        f"Restored StorageProfile '{storage_class_for_snapshot}' snapshotClass to '{original_snapshot_class}'"
    )


@pytest.fixture()
def storage_profile_without_snapshot_class(
    admin_client,
    storage_class_for_snapshot,
):
    """
    Ensure StorageProfile does not have snapshotClass set.

    Removes snapshotClass from StorageProfile if present.
    Restores original configuration after test.
    """
    if not storage_class_for_snapshot:
        pytest.skip("No storage class supports snapshots")

    storage_profile = StorageProfile(client=admin_client, name=storage_class_for_snapshot)
    original_spec = storage_profile.instance.get("spec", {})
    original_snapshot_class = original_spec.get("snapshotClass")

    if original_snapshot_class:
        # Remove snapshotClass from StorageProfile spec
        with ResourceEditor(patches={storage_profile: {"spec": {"snapshotClass": None}}}):
            storage_profile.wait_for_status(status=ResourceEditor.Status.UPDATED, timeout=TIMEOUT_10MIN)
            LOGGER.info(f"Removed spec.snapshotClass from StorageProfile '{storage_class_for_snapshot}'")
            yield {
                "storage_class": storage_class_for_snapshot,
                "storage_profile": storage_profile,
            }
        LOGGER.info(
            f"Restored StorageProfile '{storage_class_for_snapshot}' snapshotClass to '{original_snapshot_class}'"
        )
    else:
        LOGGER.info(f"StorageProfile '{storage_class_for_snapshot}' already has no snapshotClass")
        yield {
            "storage_class": storage_class_for_snapshot,
            "storage_profile": storage_profile,
        }


@pytest.fixture()
def cirros_vm_with_storage_profile(
    admin_client,
    namespace,
    request,
    storage_profile_with_snapshot_class,
):
    """Create a Cirros VM using the storage class with configured StorageProfile."""
    storage_class = storage_profile_with_snapshot_class["storage_class"]
    vm_name = request.param.get("vm_name", "vm-snapshot-test")
    dv_name = f"dv-{vm_name}"

    with create_cirros_vm(
        storage_class=storage_class,
        namespace=namespace.name,
        client=admin_client,
        dv_name=dv_name,
        vm_name=vm_name,
    ) as vm:
        vm.stop(wait=True)
        yield vm


@pytest.fixture()
def cirros_vm_without_snapshot_class(
    admin_client,
    namespace,
    request,
    storage_profile_without_snapshot_class,
):
    """Create a Cirros VM using the storage class without snapshotClass in StorageProfile."""
    storage_class = storage_profile_without_snapshot_class["storage_class"]
    vm_name = request.param.get("vm_name", "vm-fallback-test")
    dv_name = f"dv-{vm_name}"

    with create_cirros_vm(
        storage_class=storage_class,
        namespace=namespace.name,
        client=admin_client,
        dv_name=dv_name,
        vm_name=vm_name,
    ) as vm:
        vm.stop(wait=True)
        yield vm


@pytest.mark.polarion("CNV-61266")
@pytest.mark.parametrize(
    "cirros_vm_with_storage_profile",
    [pytest.param({"vm_name": "vm-cnv-61266-snapshot-class"})],
    indirect=True,
)
def test_storage_profile_snapshot_class_honored(
    admin_client,
    namespace,
    cirros_vm_with_storage_profile,
    storage_profile_with_snapshot_class,
):
    """
    Test that VMSnapshot honors StorageProfile snapshotClass setting.

    This test verifies CNV-61266: When a StorageProfile has snapshotClass configured,
    VMSnapshot should use that specific VolumeSnapshotClass instead of the default
    label-based selection.

    Steps:
        1. Configure StorageProfile with specific snapshotClass
        2. Create VM using that StorageClass
        3. Create VMSnapshot
        4. Inspect VolumeSnapshot's volumeSnapshotClassName

    Expected Result:
        VolumeSnapshot uses the snapshotClass defined in StorageProfile
    """
    expected_snapshot_class = storage_profile_with_snapshot_class["snapshot_class"]
    vm = cirros_vm_with_storage_profile

    LOGGER.info(f"Creating VMSnapshot for VM '{vm.name}' in namespace '{namespace.name}'")

    with VirtualMachineSnapshot(
        name=f"snapshot-{vm.name}",
        namespace=namespace.name,
        vm_name=vm.name,
    ) as vm_snapshot:
        vm_snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
        LOGGER.info(f"VMSnapshot '{vm_snapshot.name}' is ready")

        # Get the VolumeSnapshots created by the VMSnapshot
        volume_snapshots = list(
            VolumeSnapshot.get(
                dyn_client=admin_client,
                namespace=namespace.name,
                label_selector=f"vmSnapshot={vm_snapshot.name}",
            )
        )

        assert volume_snapshots, f"No VolumeSnapshots found for VMSnapshot '{vm_snapshot.name}'"

        # Verify each VolumeSnapshot uses the StorageProfile's snapshotClass
        for vol_snapshot in volume_snapshots:
            actual_snapshot_class = vol_snapshot.instance.spec.volumeSnapshotClassName
            LOGGER.info(
                f"VolumeSnapshot '{vol_snapshot.name}' uses VolumeSnapshotClass '{actual_snapshot_class}'"
            )

            assert actual_snapshot_class == expected_snapshot_class, (
                f"VolumeSnapshot '{vol_snapshot.name}' uses VolumeSnapshotClass '{actual_snapshot_class}', "
                f"but expected '{expected_snapshot_class}' from StorageProfile"
            )

        LOGGER.info(
            f"All VolumeSnapshots correctly use StorageProfile snapshotClass '{expected_snapshot_class}'"
        )


@pytest.mark.polarion("CNV-61266")
@pytest.mark.parametrize(
    "cirros_vm_without_snapshot_class",
    [pytest.param({"vm_name": "vm-cnv-61266-fallback"})],
    indirect=True,
)
def test_fallback_to_label_based_selection(
    admin_client,
    namespace,
    cirros_vm_without_snapshot_class,
    storage_profile_without_snapshot_class,
    volume_snapshot_classes,
):
    """
    Test that VMSnapshot falls back to label-based selection when StorageProfile has no snapshotClass.

    This test verifies CNV-61266: When a StorageProfile does not have snapshotClass configured,
    VMSnapshot should fall back to the existing label-based VolumeSnapshotClass selection logic.

    Steps:
        1. Ensure StorageProfile has no snapshotClass
        2. Create VM and VMSnapshot
        3. Verify VolumeSnapshotClass selected via labels

    Expected Result:
        Fallback selection works correctly and snapshot is created successfully
    """
    vm = cirros_vm_without_snapshot_class
    storage_class = storage_profile_without_snapshot_class["storage_class"]

    LOGGER.info(
        f"Creating VMSnapshot for VM '{vm.name}' with StorageProfile having no snapshotClass configured"
    )

    with VirtualMachineSnapshot(
        name=f"snapshot-{vm.name}",
        namespace=namespace.name,
        vm_name=vm.name,
    ) as vm_snapshot:
        vm_snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
        LOGGER.info(f"VMSnapshot '{vm_snapshot.name}' is ready")

        # Get the VolumeSnapshots created by the VMSnapshot
        volume_snapshots = list(
            VolumeSnapshot.get(
                dyn_client=admin_client,
                namespace=namespace.name,
                label_selector=f"vmSnapshot={vm_snapshot.name}",
            )
        )

        assert volume_snapshots, f"No VolumeSnapshots found for VMSnapshot '{vm_snapshot.name}'"

        # Verify VolumeSnapshot was created successfully using fallback mechanism
        for vol_snapshot in volume_snapshots:
            actual_snapshot_class = vol_snapshot.instance.spec.volumeSnapshotClassName
            LOGGER.info(
                f"VolumeSnapshot '{vol_snapshot.name}' uses VolumeSnapshotClass '{actual_snapshot_class}' (via fallback)"
            )

            # Verify the VolumeSnapshotClass exists and is compatible
            vsc_found = False
            for vsc in volume_snapshot_classes:
                if vsc.name == actual_snapshot_class:
                    vsc_found = True
                    LOGGER.info(f"VolumeSnapshotClass '{actual_snapshot_class}' found and is valid")
                    break

            assert vsc_found, f"VolumeSnapshotClass '{actual_snapshot_class}' not found in cluster"

        LOGGER.info(
            f"Fallback to label-based selection worked correctly for StorageClass '{storage_class}'"
        )


@pytest.mark.polarion("CNV-61266")
@pytest.mark.parametrize(
    "cirros_vm_with_storage_profile",
    [pytest.param({"vm_name": "vm-cnv-61266-restore"})],
    indirect=True,
)
def test_restore_with_storage_profile_snapshot_class(
    admin_client,
    namespace,
    cirros_vm_with_storage_profile,
    storage_profile_with_snapshot_class,
):
    """
    Test that VM restore works correctly with StorageProfile-specified snapshotClass.

    This test verifies CNV-61266: VM snapshots created using StorageProfile's snapshotClass
    can be successfully restored.

    Steps:
        1. Create snapshot using StorageProfile snapshotClass
        2. Restore VM from snapshot
        3. Verify restoration succeeds

    Expected Result:
        Restore works correctly with StorageProfile-specified snapshotClass
    """
    expected_snapshot_class = storage_profile_with_snapshot_class["snapshot_class"]
    vm = cirros_vm_with_storage_profile

    LOGGER.info(f"Creating VMSnapshot for VM '{vm.name}' with StorageProfile snapshotClass")

    with VirtualMachineSnapshot(
        name=f"snapshot-{vm.name}",
        namespace=namespace.name,
        vm_name=vm.name,
    ) as vm_snapshot:
        vm_snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
        LOGGER.info(f"VMSnapshot '{vm_snapshot.name}' is ready")

        # Verify snapshot uses correct VolumeSnapshotClass
        volume_snapshots = list(
            VolumeSnapshot.get(
                dyn_client=admin_client,
                namespace=namespace.name,
                label_selector=f"vmSnapshot={vm_snapshot.name}",
            )
        )

        assert volume_snapshots, f"No VolumeSnapshots found for VMSnapshot '{vm_snapshot.name}'"

        for vol_snapshot in volume_snapshots:
            actual_snapshot_class = vol_snapshot.instance.spec.volumeSnapshotClassName
            assert actual_snapshot_class == expected_snapshot_class, (
                f"VolumeSnapshot uses '{actual_snapshot_class}', expected '{expected_snapshot_class}'"
            )

        # Restore VM from snapshot
        LOGGER.info(f"Restoring VM '{vm.name}' from snapshot '{vm_snapshot.name}'")

        with VirtualMachineRestore(
            name=f"restore-{vm.name}",
            namespace=namespace.name,
            vm_name=vm.name,
            snapshot_name=vm_snapshot.name,
        ) as vm_restore:
            vm_restore.wait_restore_done(timeout=TIMEOUT_10MIN)
            LOGGER.info(f"VM restore '{vm_restore.name}' completed successfully")

            # Verify restore completed
            assert vm_restore.instance.status.complete, (
                f"VM restore '{vm_restore.name}' did not complete successfully"
            )

            # Start VM to verify it works after restore
            vm.start(wait=True)
            LOGGER.info(f"VM '{vm.name}' started successfully after restore")

            # Stop VM for cleanup
            vm.stop(wait=True)

        LOGGER.info(
            f"VM restore with StorageProfile snapshotClass '{expected_snapshot_class}' completed successfully"
        )


@pytest.mark.polarion("CNV-61266")
def test_multiple_storage_classes_with_different_snapshot_classes(
    admin_client,
    namespace,
    storage_class_for_snapshot,
    volume_snapshot_classes,
):
    """
    Test that multiple VMs on different StorageClasses use correct snapshotClass from their StorageProfile.

    This is a Tier 2 E2E test for CNV-61266: Verify that when multiple StorageClasses have
    different snapshotClass configurations in their StorageProfiles, each VM snapshot uses
    the correct VolumeSnapshotClass according to its storage.

    Steps:
        1. Create VMs on different StorageClasses
        2. Create snapshots for each
        3. Verify each uses correct snapshotClass

    Expected Result:
        All snapshots use the correct VolumeSnapshotClass from their respective StorageProfile

    Note:
        This test is marked as Tier 2 and may be skipped if only one snapshot-capable
        storage class is available in the cluster.
    """
    from ocp_resources.storage_class import StorageClass
    from pytest_testconfig import config as py_config

    # Get all snapshot-capable storage classes
    available_storage_classes = []
    all_sc_names = [[*sc][0] for sc in py_config.get("storage_class_matrix", [])]

    for sc_name in all_sc_names:
        if is_snapshot_supported_by_sc(sc_name=sc_name, client=admin_client):
            available_storage_classes.append(sc_name)

    if len(available_storage_classes) < 2:
        pytest.skip(
            f"This test requires at least 2 snapshot-capable storage classes, "
            f"but only {len(available_storage_classes)} found: {available_storage_classes}"
        )

    LOGGER.info(
        f"Found {len(available_storage_classes)} snapshot-capable storage classes: {available_storage_classes}"
    )

    # Limit to 2 storage classes for test efficiency
    test_storage_classes = available_storage_classes[:2]

    vms_and_configs = []

    try:
        # Create VMs on different storage classes and configure their StorageProfiles
        for idx, sc_name in enumerate(test_storage_classes):
            storage_profile = StorageProfile(client=admin_client, name=sc_name)
            original_spec = storage_profile.instance.get("spec", {})
            original_snapshot_class = original_spec.get("snapshotClass")

            # Find compatible VolumeSnapshotClass
            sc_provisioner = StorageClass(client=admin_client, name=sc_name).instance.provisioner
            compatible_vsc = None

            for vsc in volume_snapshot_classes:
                if vsc.instance.driver == sc_provisioner:
                    compatible_vsc = vsc.name
                    break

            if not compatible_vsc:
                LOGGER.warning(f"No compatible VolumeSnapshotClass for StorageClass '{sc_name}', skipping")
                continue

            # Set snapshotClass in StorageProfile spec
            with ResourceEditor(patches={storage_profile: {"spec": {"snapshotClass": compatible_vsc}}}):
                storage_profile.wait_for_status(status=ResourceEditor.Status.UPDATED, timeout=TIMEOUT_10MIN)
                LOGGER.info(f"Set StorageProfile '{sc_name}' spec.snapshotClass to '{compatible_vsc}'")

                # Create VM on this storage class
                vm_name = f"vm-multi-sc-{idx}"
                dv_name = f"dv-{vm_name}"

                with create_cirros_vm(
                    storage_class=sc_name,
                    namespace=namespace.name,
                    client=admin_client,
                    dv_name=dv_name,
                    vm_name=vm_name,
                ) as vm:
                    vm.stop(wait=True)
                    LOGGER.info(f"Created VM '{vm_name}' on StorageClass '{sc_name}'")

                    # Create snapshot
                    with VirtualMachineSnapshot(
                        name=f"snapshot-{vm_name}",
                        namespace=namespace.name,
                        vm_name=vm.name,
                    ) as vm_snapshot:
                        vm_snapshot.wait_ready_to_use(timeout=TIMEOUT_10MIN)
                        LOGGER.info(f"Created VMSnapshot '{vm_snapshot.name}' for VM '{vm_name}'")

                        # Verify VolumeSnapshot uses correct snapshotClass
                        volume_snapshots = list(
                            VolumeSnapshot.get(
                                dyn_client=admin_client,
                                namespace=namespace.name,
                                label_selector=f"vmSnapshot={vm_snapshot.name}",
                            )
                        )

                        assert volume_snapshots, (
                            f"No VolumeSnapshots found for VMSnapshot '{vm_snapshot.name}'"
                        )

                        for vol_snapshot in volume_snapshots:
                            actual_snapshot_class = vol_snapshot.instance.spec.volumeSnapshotClassName
                            LOGGER.info(
                                f"VolumeSnapshot '{vol_snapshot.name}' uses VolumeSnapshotClass "
                                f"'{actual_snapshot_class}' (expected: '{compatible_vsc}')"
                            )

                            assert actual_snapshot_class == compatible_vsc, (
                                f"StorageClass '{sc_name}': VolumeSnapshot uses '{actual_snapshot_class}', "
                                f"expected '{compatible_vsc}' from StorageProfile"
                            )

                        vms_and_configs.append(
                            {
                                "vm_name": vm_name,
                                "storage_class": sc_name,
                                "expected_snapshot_class": compatible_vsc,
                                "actual_snapshot_class": actual_snapshot_class,
                            }
                        )

                # ResourceEditor context manager will restore original snapshotClass
                LOGGER.info(f"Restored StorageProfile '{sc_name}' snapshotClass to '{original_snapshot_class}'")

        # Verify all VMs used correct snapshot classes
        assert len(vms_and_configs) >= 2, (
            f"Expected at least 2 VMs to be created and tested, but only {len(vms_and_configs)} succeeded"
        )

        LOGGER.info("Summary of VMs and their VolumeSnapshotClasses:")
        for config in vms_and_configs:
            LOGGER.info(
                f"  VM '{config['vm_name']}' on StorageClass '{config['storage_class']}': "
                f"used VolumeSnapshotClass '{config['actual_snapshot_class']}' "
                f"(expected: '{config['expected_snapshot_class']}')"
            )

        LOGGER.info(
            f"Successfully verified {len(vms_and_configs)} VMs on different StorageClasses "
            "use correct StorageProfile snapshotClass"
        )

    except Exception as e:
        LOGGER.error(f"Test failed with error: {e}")
        raise
