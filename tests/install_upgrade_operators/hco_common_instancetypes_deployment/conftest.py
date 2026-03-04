# -*- coding: utf-8 -*-

"""
Fixtures for CommonInstancetypesDeployment tests.

This module provides shared fixtures for testing the CommonInstancetypesDeployment
configuration feature in HCO.
"""

import pytest
from ocp_resources.resource import Resource
from ocp_resources.virtual_machine_cluster_instancetype import VirtualMachineClusterInstancetype
from ocp_resources.virtual_machine_cluster_preference import VirtualMachineClusterPreference

COMMON_INSTANCETYPE_SELECTOR = f"{Resource.ApiGroup.INSTANCETYPE_KUBEVIRT_IO}/vendor=redhat.com"


@pytest.fixture()
def common_instancetypes_list(admin_client):
    """
    List of common VirtualMachineClusterInstancetype resources.

    Args:
        admin_client: Admin kubernetes dynamic client

    Returns:
        list: List of VirtualMachineClusterInstancetype resources with vendor=redhat.com label
    """
    return list(
        VirtualMachineClusterInstancetype.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )


@pytest.fixture()
def common_preferences_list(admin_client):
    """
    List of common VirtualMachineClusterPreference resources.

    Args:
        admin_client: Admin kubernetes dynamic client

    Returns:
        list: List of VirtualMachineClusterPreference resources with vendor=redhat.com label
    """
    return list(
        VirtualMachineClusterPreference.get(
            client=admin_client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )
