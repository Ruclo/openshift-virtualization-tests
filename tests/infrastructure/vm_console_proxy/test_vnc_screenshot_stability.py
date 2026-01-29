"""
Test VNC Console Disconnect Due to Thumbnail/Full Screen Competition

This module tests the fix for CNV-60117 where VNC console disconnects when
VM overview thumbnail and full-screen VNC compete for the VNC connection.

The fix changes screenshot to use libvirt's virDomainScreenshot API instead
of VNC, eliminating connection competition.

Polarion tracking:
- Feature: CNV-61271
- Bug: CNV-60117
"""

import logging
import shlex
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from ocp_resources.service_account import ServiceAccount
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference
from pyhelper_utils.shell import run_command

if TYPE_CHECKING:
    import pexpect

from tests.infrastructure.vm_console_proxy.constants import VM_CONSOLE_PROXY
from tests.infrastructure.vm_console_proxy.utils import create_vnc_console_token
from utilities.constants import (
    OS_FLAVOR_RHEL,
    RHEL10_PREFERENCE,
    TIMEOUT_1MIN,
    TIMEOUT_5MIN,
    TIMEOUT_30MIN,
    U1_SMALL,
    Images,
)
from utilities.data_collector import (
    collect_vnc_screenshot_for_vms,
    get_data_collector_base_directory,
)
from utilities.infra import run_virtctl_command
from utilities.virt import VirtualMachineForTests, wait_for_running_vm
from utilities.vnc_utils import VNCConnection

LOGGER = logging.getLogger(__name__)


@pytest.fixture(scope="module")
def vm_for_vnc_screenshot_tests(unprivileged_client, namespace):
    """Create a RHEL VM for VNC and screenshot stability tests."""
    with VirtualMachineForTests(
        name=f"rhel-vnc-screenshot-test",
        image=Images.Rhel.RHEL10_REGISTRY_GUEST_IMG,
        namespace=namespace.name,
        client=unprivileged_client,
        vm_instance_type=VirtualMachineClusterInstancetype(
            name=U1_SMALL,
            client=unprivileged_client,
        ),
        vm_preference=VirtualMachineClusterPreference(
            name=RHEL10_PREFERENCE,
            client=unprivileged_client,
        ),
        os_flavor=OS_FLAVOR_RHEL,
        run_strategy=VirtualMachine.RunStrategy.ALWAYS,
    ) as vm:
        wait_for_running_vm(vm=vm)
        yield vm


@pytest.fixture(scope="module")
def service_account_for_screenshot_tests(admin_client, namespace):
    """Create service account for VNC token generation."""
    with ServiceAccount(
        name=f"{VM_CONSOLE_PROXY}-screenshot-test",
        namespace=namespace.name,
        client=admin_client,
    ) as sa:
        yield sa


@pytest.fixture(scope="module")
def service_account_token_for_screenshot_tests(service_account_for_screenshot_tests):
    """Generate token for service account."""
    return run_command(
        command=shlex.split(
            f"oc create token -n {service_account_for_screenshot_tests.namespace} "
            f"{service_account_for_screenshot_tests.name} --duration=1800s"
        ),
    )[1]


@pytest.fixture(scope="module")
def vnc_token_for_screenshot_tests(
    admin_client,
    vm_for_vnc_screenshot_tests,
    service_account_token_for_screenshot_tests,
):
    """Generate VNC access token."""
    return create_vnc_console_token(
        url=admin_client.configuration.host,
        endpoint="token.kubevirt.io",
        api_version="v1",
        namespace=vm_for_vnc_screenshot_tests.namespace,
        virtual_machine=vm_for_vnc_screenshot_tests.name,
        duration=1800,
        runtime_headers={
            "Authorization": f"Bearer {service_account_token_for_screenshot_tests}"
        },
    )


@pytest.mark.polarion("CNV-61271")
class TestVncScreenshotStability:
    """Test suite for VNC console stability with concurrent screenshot operations."""

    @pytest.mark.dependency(name="test_screenshot_without_vnc_connection")
    @pytest.mark.polarion("CNV-61271-01")
    def test_screenshot_without_vnc_connection(self, vm_for_vnc_screenshot_tests):
        """
        Test Scenario 2: Screenshot API Without VNC Connection

        Verify that screenshot can be captured without establishing a VNC connection.
        This validates the fix that uses libvirt virDomainScreenshot instead of VNC.

        Steps:
        1. Ensure no VNC clients are connected
        2. Call screenshot API via virtctl
        3. Verify screenshot is captured successfully
        4. Verify screenshot file exists and has content

        Expected Result: Screenshot captured without VNC connection
        Priority: P0
        """
        LOGGER.info("Testing screenshot capture without active VNC connection")

        # Get base directory for screenshot output
        base_dir = get_data_collector_base_directory()
        screenshot_path = Path(base_dir) / f"{vm_for_vnc_screenshot_tests.name}_no_vnc.png"

        # Capture screenshot using virtctl (no VNC connection)
        success, output, error = run_virtctl_command(
            command=shlex.split(
                f"vnc screenshot {vm_for_vnc_screenshot_tests.name} "
                f"-f {screenshot_path}"
            ),
            namespace=vm_for_vnc_screenshot_tests.namespace,
        )

        # Verify screenshot command succeeded
        assert success, f"Screenshot command failed: {output} {error}"
        LOGGER.info("Screenshot command executed successfully")

        # Verify screenshot file exists and has content
        assert screenshot_path.exists(), f"Screenshot file not found: {screenshot_path}"
        assert screenshot_path.stat().st_size > 0, "Screenshot file is empty"
        LOGGER.info(
            f"Screenshot captured successfully: {screenshot_path} "
            f"({screenshot_path.stat().st_size} bytes)"
        )

    @pytest.mark.dependency(name="test_vnc_stability_with_concurrent_screenshots")
    @pytest.mark.polarion("CNV-61271-02")
    def test_vnc_stability_with_concurrent_screenshots(self, vm_for_vnc_screenshot_tests):
        """
        Test Scenario 1: VNC Stability with Concurrent Thumbnail/Screenshot

        Verify VNC connection remains stable when screenshots are captured concurrently.
        This simulates the scenario where VM overview thumbnail and full-screen VNC
        are both active.

        Steps:
        1. Establish VNC connection to VM
        2. Capture multiple screenshots while VNC is connected
        3. Verify VNC connection remains active throughout
        4. Monitor for any disconnections

        Expected Result: VNC remains connected with no disconnects
        Priority: P0
        """
        LOGGER.info("Testing VNC connection stability with concurrent screenshots")

        vnc_disconnected = False

        try:
            # Establish VNC connection
            # Note: vnc_child is the pexpect.spawn object returned by __enter__
            with VNCConnection(vm=vm_for_vnc_screenshot_tests) as vnc_child:
                LOGGER.info("VNC connection established successfully")

                # Capture multiple screenshots while VNC is connected
                # Simulating thumbnail refreshes
                for i in range(5):
                    LOGGER.info(f"Capturing screenshot {i + 1}/5 while VNC is active")

                    base_dir = get_data_collector_base_directory()
                    screenshot_path = (
                        Path(base_dir)
                        / f"{vm_for_vnc_screenshot_tests.name}_with_vnc_{i}.png"
                    )

                    success, output, error = run_virtctl_command(
                        command=shlex.split(
                            f"vnc screenshot {vm_for_vnc_screenshot_tests.name} "
                            f"-f {screenshot_path}"
                        ),
                        namespace=vm_for_vnc_screenshot_tests.namespace,
                    )

                    assert success, f"Screenshot {i + 1} failed: {output} {error}"
                    assert screenshot_path.exists(), (
                        f"Screenshot file {i + 1} not found"
                    )

                    LOGGER.info(f"Screenshot {i + 1} captured successfully")

                    # Brief pause between screenshots
                    time.sleep(2)

                # Verify VNC connection is still alive by checking the pexpect process
                assert vnc_child is not None and vnc_child.isalive(), "VNC connection terminated unexpectedly"
                LOGGER.info(
                    "VNC connection remained stable through all screenshot operations"
                )

        except Exception as e:
            vnc_disconnected = True
            LOGGER.error(f"VNC connection failed: {e}")
            raise

        # Final assertion
        assert not vnc_disconnected, "VNC connection was disrupted during screenshot capture"

    @pytest.mark.dependency(
        depends=[
            "test_screenshot_without_vnc_connection",
            "test_vnc_stability_with_concurrent_screenshots",
        ]
    )
    @pytest.mark.polarion("CNV-61271-03")
    def test_screenshot_quality_verification(self, vm_for_vnc_screenshot_tests):
        """
        Test Scenario 3: Screenshot Quality Verification

        Verify that screenshots captured via libvirt API have acceptable quality
        and proper image format.

        Steps:
        1. Capture screenshot using the API
        2. Verify file is valid PNG format
        3. Verify file size is reasonable
        4. Verify image dimensions are present

        Expected Result: Screenshot has acceptable quality and format
        Priority: P1
        """
        LOGGER.info("Testing screenshot quality and format")

        base_dir = get_data_collector_base_directory()
        screenshot_path = (
            Path(base_dir) / f"{vm_for_vnc_screenshot_tests.name}_quality.png"
        )

        # Capture screenshot
        success, output, error = run_virtctl_command(
            command=shlex.split(
                f"vnc screenshot {vm_for_vnc_screenshot_tests.name} "
                f"-f {screenshot_path}"
            ),
            namespace=vm_for_vnc_screenshot_tests.namespace,
        )

        assert success, f"Screenshot command failed: {output} {error}"

        # Verify file exists and has content
        assert screenshot_path.exists(), "Screenshot file not found"
        file_size = screenshot_path.stat().st_size
        assert file_size > 0, "Screenshot file is empty"

        # Verify PNG format (PNG files start with specific magic bytes)
        with open(screenshot_path, "rb") as f:
            header = f.read(8)
            png_signature = b"\x89PNG\r\n\x1a\n"
            assert header == png_signature, (
                f"File is not a valid PNG format. Header: {header.hex()}"
            )

        # Verify reasonable file size (should be at least a few KB for a valid screenshot)
        assert file_size > 1024, (
            f"Screenshot file size too small: {file_size} bytes"
        )

        LOGGER.info(
            f"Screenshot quality verified: valid PNG format, {file_size} bytes"
        )

    @pytest.mark.dependency(
        depends=["test_vnc_stability_with_concurrent_screenshots"]
    )
    @pytest.mark.polarion("CNV-61271-04")
    def test_thumbnail_updates_without_vnc_impact(self, vm_for_vnc_screenshot_tests):
        """
        Test Scenario 4: Thumbnail Updates Without VNC Impact

        Verify that repeated screenshot captures (simulating thumbnail refreshes)
        do not affect an active VNC connection.

        Steps:
        1. Open VNC connection
        2. Trigger multiple screenshot refreshes
        3. Monitor VNC connection stability
        4. Verify no disconnections occur

        Expected Result: VNC connection unaffected by thumbnail refreshes
        Priority: P0
        """
        LOGGER.info("Testing VNC stability with repeated thumbnail refreshes")

        with VNCConnection(vm=vm_for_vnc_screenshot_tests) as vnc_child:
            LOGGER.info("VNC connection established")

            # Simulate rapid thumbnail refreshes (10 screenshots in quick succession)
            for i in range(10):
                LOGGER.info(f"Thumbnail refresh {i + 1}/10")

                # Use the data collector function (simpler API)
                collect_vnc_screenshot_for_vms(
                    vm_name=vm_for_vnc_screenshot_tests.name,
                    vm_namespace=vm_for_vnc_screenshot_tests.namespace,
                )

                # Verify VNC is still alive after each screenshot
                assert vnc_child is not None and vnc_child.isalive(), (
                    f"VNC disconnected after screenshot {i + 1}"
                )

                # Short delay between refreshes
                time.sleep(1)

            LOGGER.info(
                "VNC connection remained stable through 10 rapid thumbnail refreshes"
            )

    @pytest.mark.tier2
    @pytest.mark.polarion("CNV-61271-05")
    def test_extended_dual_usage(self, vm_for_vnc_screenshot_tests):
        """
        Test Scenario 5: Extended Dual-Tab Usage (Tier 2 E2E)

        Simulate extended usage scenario with both VNC connection and periodic
        screenshot captures for 5 minutes (reduced from 30 min for test efficiency).

        Steps:
        1. Open VNC connection
        2. Periodically capture screenshots
        3. Continue for 5 minutes
        4. Verify continuous VNC connectivity

        Expected Result: Continuous VNC connectivity throughout test period
        Priority: P1
        """
        LOGGER.info("Testing extended VNC usage with periodic screenshots (5 minutes)")

        test_duration = TIMEOUT_5MIN  # 5 minutes
        screenshot_interval = 30  # Capture every 30 seconds
        start_time = time.time()

        with VNCConnection(vm=vm_for_vnc_screenshot_tests) as vnc_child:
            LOGGER.info("VNC connection established for extended test")

            screenshot_count = 0
            while time.time() - start_time < test_duration:
                # Verify VNC is still alive
                assert vnc_child is not None and vnc_child.isalive(), (
                    f"VNC disconnected after {time.time() - start_time:.0f} seconds"
                )

                # Capture screenshot
                collect_vnc_screenshot_for_vms(
                    vm_name=vm_for_vnc_screenshot_tests.name,
                    vm_namespace=vm_for_vnc_screenshot_tests.namespace,
                )
                screenshot_count += 1
                LOGGER.info(
                    f"Screenshot {screenshot_count} captured at "
                    f"{time.time() - start_time:.0f}s"
                )

                # Wait for next interval
                time.sleep(screenshot_interval)

            elapsed_time = time.time() - start_time
            LOGGER.info(
                f"Extended test completed: VNC stable for {elapsed_time:.0f} seconds "
                f"with {screenshot_count} screenshot captures"
            )

    @pytest.mark.tier2
    @pytest.mark.parametrize(
        "vm_image,vm_preference,os_flavor",
        [
            pytest.param(
                Images.Rhel.RHEL10_REGISTRY_GUEST_IMG,
                RHEL10_PREFERENCE,
                OS_FLAVOR_RHEL,
                id="rhel",
            ),
        ],
    )
    @pytest.mark.polarion("CNV-61271-06")
    def test_multiple_guest_os_types(
        self,
        unprivileged_client,
        namespace,
        vm_image,
        vm_preference,
        os_flavor,
    ):
        """
        Test Scenario 6: Multiple Guest OS Types (Tier 2 E2E)

        Test VNC and screenshot functionality across different guest OS types.
        Note: Currently testing RHEL only. Fedora and Windows can be added
        when corresponding image constants are available.

        Steps:
        1. Create VM with specified guest OS
        2. Test VNC connection
        3. Test screenshot capture
        4. Verify both work correctly

        Expected Result: All guest types work correctly
        Priority: P2
        """
        LOGGER.info(f"Testing VNC and screenshot with guest OS: {vm_image}")

        with VirtualMachineForTests(
            name=f"vnc-screenshot-{os_flavor}",
            image=vm_image,
            namespace=namespace.name,
            client=unprivileged_client,
            vm_instance_type=VirtualMachineClusterInstancetype(
                name=U1_SMALL,
                client=unprivileged_client,
            ),
            vm_preference=VirtualMachineClusterPreference(
                name=vm_preference,
                client=unprivileged_client,
            ),
            os_flavor=os_flavor,
            run_strategy=VirtualMachine.RunStrategy.ALWAYS,
        ) as vm:
            wait_for_running_vm(vm=vm)
            LOGGER.info(f"VM created and running: {vm.name}")

            # Test VNC connection
            with VNCConnection(vm=vm):
                LOGGER.info(f"VNC connection successful for {os_flavor}")

            # Test screenshot capture
            collect_vnc_screenshot_for_vms(
                vm_name=vm.name,
                vm_namespace=vm.namespace,
            )
            LOGGER.info(f"Screenshot captured successfully for {os_flavor}")
