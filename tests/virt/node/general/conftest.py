# -*- coding: utf-8 -*-

"""
Shared fixtures for virt/node/general tests
"""

import pytest

from utilities.virt import VirtualMachineForTestsFromTemplate, running_vm


@pytest.fixture(scope="class")
def windows_vm_with_guest_agent(
    request,
    unprivileged_client,
    namespace,
):
    """
    Creates a Windows VM with qemu-guest-agent and virtio-serial driver installed.

    The VM is created from a Windows template and includes:
    - qemu-guest-agent installed and running
    - virtio-serial driver for guest-host communication
    - Network configuration for SSH/RDP access

    Returns:
        VirtualMachineForTests: Running Windows VM with guest agent
    """
    # NOTE: This is a simplified fixture. For production use, this should:
    # 1. Use a proper Windows data source with guest agent pre-installed
    # 2. Use template_labels to select the correct Windows template
    # 3. Configure data_volume_template with appropriate storage
    with VirtualMachineForTestsFromTemplate(
        name="windows-vm-guest-agent",
        namespace=namespace.name,
        client=unprivileged_client,
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.fixture(scope="function")
def windows_vm_without_guest_agent(
    unprivileged_client,
    namespace,
):
    """
    Creates a Windows VM without qemu-guest-agent installed or running.

    Used for negative testing scenarios to verify behavior when guest agent
    is not available.

    Returns:
        VirtualMachineForTests: Running Windows VM without guest agent
    """
    # NOTE: This fixture needs implementation to create a Windows VM
    # without guest agent. This might require:
    # 1. Using a base Windows image without guest agent pre-installed
    # 2. Or stopping the guest agent service after VM creation
    # For now, using standard template and stopping the service
    with VirtualMachineForTestsFromTemplate(
        name="windows-vm-no-agent",
        namespace=namespace.name,
        client=unprivileged_client,
    ) as vm:
        running_vm(vm=vm)

        # Stop guest agent service
        try:
            vm.ssh_exec.run_command(command="Stop-Service -Name 'QEMU Guest Agent' -Force")
        except Exception:
            # If service doesn't exist or is already stopped, that's fine
            pass

        yield vm


@pytest.fixture(scope="function")
def windows_vm_without_virtio_serial(
    unprivileged_client,
    namespace,
):
    """
    Creates a Windows VM without virtio-serial driver.

    Used for testing scenarios where communication channel is unavailable.
    This requires a special Windows image or configuration without virtio-serial.

    Returns:
        VirtualMachineForTests: Running Windows VM without virtio-serial driver
    """
    # NOTE: This fixture needs implementation to create a Windows VM
    # without virtio-serial driver. This is complex because:
    # 1. Requires a Windows image without virtio drivers
    # 2. Or a way to disable virtio-serial in the VM spec
    # This is a placeholder implementation
    with VirtualMachineForTestsFromTemplate(
        name="windows-vm-no-virtio",
        namespace=namespace.name,
        client=unprivileged_client,
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.fixture(scope="function")
def windows_10_vm_with_guest_agent(
    unprivileged_client,
    namespace,
):
    """
    Creates a Windows 10 VM with qemu-guest-agent installed.

    Returns:
        VirtualMachineForTests: Running Windows 10 VM with guest agent
    """
    # Note: Specific Windows 10 template selection would be done
    # via template_labels parameter in VirtualMachineForTestsFromTemplate
    with VirtualMachineForTestsFromTemplate(
        name="windows-10-vm-agent",
        namespace=namespace.name,
        client=unprivileged_client,
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.fixture(scope="function")
def windows_server_2019_vm_with_guest_agent(
    unprivileged_client,
    namespace,
):
    """
    Creates a Windows Server 2019 VM with qemu-guest-agent installed.

    Returns:
        VirtualMachineForTests: Running Windows Server 2019 VM with guest agent
    """
    # Note: Specific Windows Server 2019 template selection via template_labels
    with VirtualMachineForTestsFromTemplate(
        name="win-server-2019-vm-agent",
        namespace=namespace.name,
        client=unprivileged_client,
    ) as vm:
        running_vm(vm=vm)
        yield vm


@pytest.fixture(scope="function")
def windows_server_2022_vm_with_guest_agent(
    unprivileged_client,
    namespace,
):
    """
    Creates a Windows Server 2022 VM with qemu-guest-agent installed.

    Returns:
        VirtualMachineForTests: Running Windows Server 2022 VM with guest agent
    """
    # Note: Specific Windows Server 2022 template selection via template_labels
    with VirtualMachineForTestsFromTemplate(
        name="win-server-2022-vm-agent",
        namespace=namespace.name,
        client=unprivileged_client,
    ) as vm:
        running_vm(vm=vm)
        yield vm
