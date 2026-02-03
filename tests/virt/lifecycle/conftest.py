# -*- coding: utf-8 -*-

"""
Shared fixtures for VMI lifecycle tests including reset functionality.

This module provides pytest fixtures for creating test VMs, managing
RBAC test users, and handling boot time tracking utilities.
"""

import logging
from contextlib import contextmanager
from typing import Generator, Tuple

import pytest
from fake_kubernetes_client.dynamic_client import FakeDynamicClient
from kubernetes.dynamic import DynamicClient
from ocp_resources.cluster_role import ClusterRole
from ocp_resources.cluster_role_binding import ClusterRoleBinding
from ocp_resources.namespace import Namespace
from ocp_resources.pod import Pod
from ocp_resources.role import Role
from ocp_resources.role_binding import RoleBinding
from ocp_resources.secret import Secret
from ocp_resources.service_account import ServiceAccount
from ocp_resources.virtual_machine import VirtualMachine
from ocp_resources.virtual_machine_instance import VirtualMachineInstance

from utilities.constants import (
    TIMEOUT_5MIN,
    UNPRIVILEGED_PASSWORD,
    UNPRIVILEGED_USER,
    VIRT_LAUNCHER,
    Images,
)
from utilities.infra import get_pod_by_name_prefix, login_with_user_password
from utilities.virt import (
    VirtualMachineForTests,
    fedora_vm_body,
    running_vm,
    wait_for_ssh_connectivity,
)

LOGGER = logging.getLogger(__name__)


@pytest.fixture()
def running_alpine_vmi(
    unprivileged_client: DynamicClient, namespace: Namespace
) -> Generator[VirtualMachineForTests, None, None]:
    """
    Fixture providing a running Alpine Linux VMI with SSH access.

    Args:
        unprivileged_client: Kubernetes client with unprivileged permissions
        namespace: Test namespace

    Yields:
        VirtualMachine: Running VM with SSH connectivity
    """
    name = "alpine-vmi-reset-test"
    LOGGER.info(f"Creating Alpine VMI: {name}")

    with VirtualMachineForTests(
        client=unprivileged_client,
        name=name,
        namespace=namespace.name,
        body=fedora_vm_body(name=name),
        memory_requests="512Mi",
    ) as vm:
        running_vm(vm=vm)
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)
        LOGGER.info(f"Alpine VMI {name} is running and SSH accessible")
        yield vm


@pytest.fixture()
def running_rhel9_vmi(
    unprivileged_client: DynamicClient,
    namespace: Namespace,
    golden_image_data_volume_template_for_test_scope_function: dict,
) -> Generator[VirtualMachineForTests, None, None]:
    """
    Fixture providing a running RHEL 9 VMI with SSH access.

    Args:
        unprivileged_client: Kubernetes client with unprivileged permissions
        namespace: Test namespace
        golden_image_data_volume_template_for_test_scope_function: RHEL image template

    Yields:
        VirtualMachine: Running VM with SSH connectivity
    """
    name = "rhel9-vmi-reset-test"
    LOGGER.info(f"Creating RHEL 9 VMI: {name}")

    with VirtualMachineForTests(
        client=unprivileged_client,
        name=name,
        namespace=namespace.name,
        memory_requests=Images.Rhel.DEFAULT_MEMORY_SIZE,
        data_volume_template=golden_image_data_volume_template_for_test_scope_function,
    ) as vm:
        running_vm(vm=vm)
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)
        LOGGER.info(f"RHEL 9 VMI {name} is running and SSH accessible")
        yield vm


@pytest.fixture()
def stopped_vmi(
    unprivileged_client: DynamicClient, namespace: Namespace
) -> Generator[VirtualMachineForTests, None, None]:
    """
    Fixture providing a VMI in Stopped state.

    Args:
        unprivileged_client: Kubernetes client with unprivileged permissions
        namespace: Test namespace

    Yields:
        VirtualMachine: VM in Stopped phase
    """
    name = "stopped-vmi-reset-test"
    LOGGER.info(f"Creating stopped VMI: {name}")

    with VirtualMachineForTests(
        client=unprivileged_client,
        name=name,
        namespace=namespace.name,
        body=fedora_vm_body(name=name),
        run_strategy=VirtualMachine.RunStrategy.MANUAL,
    ) as vm:
        LOGGER.info(f"VMI {name} created in stopped state")
        yield vm


@pytest.fixture()
def paused_vmi(
    unprivileged_client: DynamicClient, namespace: Namespace
) -> Generator[VirtualMachineForTests, None, None]:
    """
    Fixture providing a VMI in Paused state.

    Args:
        unprivileged_client: Kubernetes client with unprivileged permissions
        namespace: Test namespace

    Yields:
        VirtualMachine: VM in Paused phase
    """
    name = "paused-vmi-reset-test"
    LOGGER.info(f"Creating VMI to pause: {name}")

    with VirtualMachineForTests(
        client=unprivileged_client,
        name=name,
        namespace=namespace.name,
        body=fedora_vm_body(name=name),
    ) as vm:
        running_vm(vm=vm)
        LOGGER.info(f"Pausing VMI {name}")
        vm.pause(wait=True)
        LOGGER.info(f"VMI {name} is paused")
        yield vm


@pytest.fixture()
def vmi_with_persistent_disk(
    unprivileged_client: DynamicClient,
    namespace: Namespace,
    golden_image_data_volume_template_for_test_scope_function: dict,
) -> Generator[VirtualMachineForTests, None, None]:
    """
    Fixture providing a running VMI with persistent data volume.

    Args:
        unprivileged_client: Kubernetes client with unprivileged permissions
        namespace: Test namespace
        golden_image_data_volume_template_for_test_scope_function: Data volume template

    Yields:
        VirtualMachine: Running VM with persistent storage
    """
    name = "vmi-with-persistent-disk"
    LOGGER.info(f"Creating VMI with persistent disk: {name}")

    with VirtualMachineForTests(
        client=unprivileged_client,
        name=name,
        namespace=namespace.name,
        memory_requests=Images.Rhel.DEFAULT_MEMORY_SIZE,
        data_volume_template=golden_image_data_volume_template_for_test_scope_function,
    ) as vm:
        running_vm(vm=vm)
        wait_for_ssh_connectivity(vm=vm, timeout=TIMEOUT_5MIN)
        LOGGER.info(f"VMI {name} is running with persistent disk")
        yield vm


@pytest.fixture()
def test_user_with_edit_role(
    admin_client: DynamicClient,
    namespace: Namespace,
    identity_provider_with_htpasswd,
) -> Generator[DynamicClient | FakeDynamicClient, None, None]:
    """
    Fixture providing a test user with 'edit' role in test namespace.

    Args:
        admin_client: Admin Kubernetes client
        namespace: Test namespace
        identity_provider_with_htpasswd: Identity provider setup

    Yields:
        DynamicClient: Client configured with test user credentials
    """
    LOGGER.info(f"Creating test user {UNPRIVILEGED_USER} with edit role")

    with RoleBinding(
        name=f"{UNPRIVILEGED_USER}-edit",
        namespace=namespace.name,
        client=admin_client,
        subjects_kind="User",
        subjects_name=UNPRIVILEGED_USER,
        role_ref_kind="ClusterRole",
        role_ref_name="edit",
    ):
        login_with_user_password(
            api_address=admin_client.configuration.host,
            user=UNPRIVILEGED_USER,
            password=UNPRIVILEGED_PASSWORD,
        )
        from ocp_resources.resource import get_client

        user_client = get_client()
        LOGGER.info(f"User {UNPRIVILEGED_USER} logged in with edit role")
        yield user_client


@pytest.fixture()
def test_user_with_admin_role(
    admin_client: DynamicClient,
    namespace: Namespace,
    identity_provider_with_htpasswd,
) -> Generator[DynamicClient | FakeDynamicClient, None, None]:
    """
    Fixture providing a test user with 'admin' role in test namespace.

    Args:
        admin_client: Admin Kubernetes client
        namespace: Test namespace
        identity_provider_with_htpasswd: Identity provider setup

    Yields:
        DynamicClient: Client configured with test user credentials
    """
    LOGGER.info(f"Creating test user {UNPRIVILEGED_USER} with admin role")

    with RoleBinding(
        name=f"{UNPRIVILEGED_USER}-admin",
        namespace=namespace.name,
        client=admin_client,
        subjects_kind="User",
        subjects_name=UNPRIVILEGED_USER,
        role_ref_kind="ClusterRole",
        role_ref_name="admin",
    ):
        login_with_user_password(
            api_address=admin_client.configuration.host,
            user=UNPRIVILEGED_USER,
            password=UNPRIVILEGED_PASSWORD,
        )
        from ocp_resources.resource import get_client

        user_client = get_client()
        LOGGER.info(f"User {UNPRIVILEGED_USER} logged in with admin role")
        yield user_client


@pytest.fixture()
def test_user_with_view_role(
    admin_client: DynamicClient,
    namespace: Namespace,
    identity_provider_with_htpasswd,
) -> Generator[DynamicClient | FakeDynamicClient, None, None]:
    """
    Fixture providing a test user with 'view' role in test namespace.

    Args:
        admin_client: Admin Kubernetes client
        namespace: Test namespace
        identity_provider_with_htpasswd: Identity provider setup

    Yields:
        DynamicClient: Client configured with test user credentials
    """
    LOGGER.info(f"Creating test user {UNPRIVILEGED_USER} with view role")

    with RoleBinding(
        name=f"{UNPRIVILEGED_USER}-view",
        namespace=namespace.name,
        client=admin_client,
        subjects_kind="User",
        subjects_name=UNPRIVILEGED_USER,
        role_ref_kind="ClusterRole",
        role_ref_name="view",
    ):
        login_with_user_password(
            api_address=admin_client.configuration.host,
            user=UNPRIVILEGED_USER,
            password=UNPRIVILEGED_PASSWORD,
        )
        from ocp_resources.resource import get_client

        user_client = get_client()
        LOGGER.info(f"User {UNPRIVILEGED_USER} logged in with view role")
        yield user_client


@pytest.fixture()
def test_user_with_custom_role(
    admin_client: DynamicClient,
    namespace: Namespace,
    identity_provider_with_htpasswd,
) -> Generator[DynamicClient | FakeDynamicClient, None, None]:
    """
    Fixture providing a test user with custom role (VMI read/write, no reset).

    Args:
        admin_client: Admin Kubernetes client
        namespace: Test namespace
        identity_provider_with_htpasswd: Identity provider setup

    Yields:
        DynamicClient: Client configured with test user credentials
    """
    role_name = "vmi-readwrite-no-reset"
    LOGGER.info(f"Creating custom role {role_name} for user {UNPRIVILEGED_USER}")

    with Role(
        name=role_name,
        namespace=namespace.name,
        client=admin_client,
        rules=[
            {
                "apiGroups": ["kubevirt.io"],
                "resources": ["virtualmachineinstances"],
                "verbs": ["get", "list", "watch", "create", "update", "patch", "delete"],
            },
        ],
    ):
        with RoleBinding(
            name=f"{UNPRIVILEGED_USER}-{role_name}",
            namespace=namespace.name,
            client=admin_client,
            subjects_kind="User",
            subjects_name=UNPRIVILEGED_USER,
            role_ref_kind="Role",
            role_ref_name=role_name,
        ):
            login_with_user_password(
                api_address=admin_client.configuration.host,
                user=UNPRIVILEGED_USER,
                password=UNPRIVILEGED_PASSWORD,
            )
            from ocp_resources.resource import get_client

            user_client = get_client()
            LOGGER.info(f"User {UNPRIVILEGED_USER} logged in with custom role (no reset permission)")
            yield user_client


def get_vmi_launcher_pod(vmi: VirtualMachineInstance, namespace: str) -> Pod:
    """
    Get the virt-launcher pod for a VMI.

    Args:
        vmi: VirtualMachineInstance object
        namespace: Namespace name

    Returns:
        Pod: The virt-launcher pod for the VMI
    """
    pod_prefix = f"{VIRT_LAUNCHER}-{vmi.name}"
    pods = get_pod_by_name_prefix(
        dyn_client=vmi.client,
        pod_prefix=pod_prefix,
        namespace=namespace,
        get_all=True,
    )
    if isinstance(pods, list):
        return Pod(name=pods[0].name, namespace=namespace, client=vmi.client)
    return Pod(name=pods.name, namespace=namespace, client=vmi.client)


def get_boot_time_from_vm(vm: VirtualMachine) -> str:
    """
    Get boot time from VM using 'uptime -s' command.

    Args:
        vm: VirtualMachine object with SSH access

    Returns:
        str: Boot time string from 'uptime -s'
    """
    result = vm.ssh_exec.run_command(command="uptime -s")  # type: ignore[attr-defined]
    boot_time = result[1].strip()
    LOGGER.info(f"Boot time from VM {vm.name}: {boot_time}")
    return boot_time
