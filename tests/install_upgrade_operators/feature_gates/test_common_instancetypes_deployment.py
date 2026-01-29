"""
Test for CNV-61256: Unable to Disable Common-Instancetypes Deployment from HCO

Ticket: https://issues.redhat.com/browse/CNV-61256
Related Bug: https://issues.redhat.com/browse/CNV-59564
Reported: 2024
Summary: In 4.17, the commonInstanceTypesDeploymentGate is included in mandatory
feature gate list of HCO and disabling it doesn't seem to be possible even using HCO
jsonpatch annotations. In 4.18, it is configurable in kubevirt using
"CommonInstancetypesDeployment" as per CNV-44447.

This test validates the fix which introduces the CommonInstancetypesDeployment field
in HCO spec to control the deployment of common-instancetypes.
"""

"""
TEST PLAN: CNV-61256 - Unable to Disable Common-Instancetypes Deployment from HCO

## Metadata & Tracking

| Field                  | Details                                                                |
| :--------------------- | :--------------------------------------------------------------------- |
| **Enhancement(s)**     | N/A - Bug Fix / Feature Enhancement                                    |
| **Feature in Jira**    | [CNV-61256](https://issues.redhat.com/browse/CNV-61256)                |
| **Jira Tracking**      | [CNV-59564](https://issues.redhat.com/browse/CNV-59564) (Bug Fix)      |
| **QE Owner(s)**        | Stuart Gott                                                            |
| **Owning SIG**         | sig-hco                                                                |
| **Participating SIGs** | sig-hco, sig-compute                                                   |

## Related GitHub Pull Requests

| PR Link | Repository | Source Jira Issue | Description |
| :------ | :--------- | :---------------- | :---------- |
| [kubevirt/hyperconverged-cluster-operator#3471](https://github.com/kubevirt/hyperconverged-cluster-operator/pull/3471) | kubevirt/hyperconverged-cluster-operator | CNV-59564 | fix(api): Introduce CommonInstancetypesDeployment configurable |

## BUG ANALYSIS:
- Root Cause: commonInstanceTypesDeploymentGate was hardcoded in mandatory feature gate list
- Affected Components: HCO, SSP operator, common-instancetypes
- Impact: Users unable to disable bundled instancetypes to use custom ones
- Manifestation: commonInstancetypesDeployment field not available in HCO spec

## TEST STRATEGY:
Validate that users can control common-instancetypes deployment via HCO CR:
1. Test disabling common-instancetypes removes resources
2. Test enabling common-instancetypes deploys resources
3. Test default behavior is enabled
4. Test setting persists across HCO reconciliation

## TEST COVERAGE MATRIX:
- Scenario 1 (P0): Disable common-instancetypes
- Scenario 2 (P0): Enable common-instancetypes
- Scenario 3 (P0): Verify default behavior
- Scenario 4 (P1): Verify persistence across reconciliation

## TEST DATA:
- Common-instancetypes label selector: instancetype.kubevirt.io/vendor=redhat.com
- HCO spec field: commonInstancetypesDeployment
- Valid values: Enabled, Disabled

## ENVIRONMENT REQUIREMENTS:
- OCP 4.17+ with OpenShift Virtualization 4.17+
- Standard cluster topology
- HCO with CommonInstancetypesDeployment field support

## EXECUTION NOTES:
- Each test scenario uses ResourceEditorValidateHCOReconcile for atomic updates
- Tests verify both HCO spec and actual resource state
- Cleanup is automatic via context manager pattern
"""

import logging

import pytest
from ocp_resources.ssp import SSP
from ocp_resources.virtual_machine_cluster_instancetype import (
    VirtualMachineClusterInstancetype,
)
from timeout_sampler import TimeoutExpiredError, TimeoutSampler

from utilities.constants import TIMEOUT_5MIN
from utilities.hco import ResourceEditorValidateHCOReconcile

LOGGER = logging.getLogger(__name__)

# Constants for common-instancetypes
COMMON_INSTANCETYPE_SELECTOR = "instancetype.kubevirt.io/vendor=redhat.com"
COMMON_INSTANCETYPES_DEPLOYMENT = "commonInstancetypesDeployment"
DEPLOYMENT_ENABLED = "Enabled"
DEPLOYMENT_DISABLED = "Disabled"

pytestmark = [pytest.mark.sno, pytest.mark.post_upgrade]


def get_common_instancetypes(client):
    """
    Get all common instancetypes deployed by SSP.

    Args:
        client: Kubernetes client

    Returns:
        list: List of VirtualMachineClusterInstancetype resources with vendor=redhat.com label
    """
    return list(
        VirtualMachineClusterInstancetype.get(
            client=client,
            label_selector=COMMON_INSTANCETYPE_SELECTOR,
        )
    )


def wait_for_common_instancetypes_state(client, expected_state, timeout=TIMEOUT_5MIN):
    """
    Wait for common-instancetypes to reach expected state (present or absent).

    Args:
        client: Kubernetes client
        expected_state (str): Either "present" or "absent"
        timeout (int): Timeout in seconds

    Raises:
        TimeoutExpiredError: If instancetypes don't reach expected state
    """
    LOGGER.info(f"Waiting for common-instancetypes to be {expected_state}")
    sampler = TimeoutSampler(
        wait_timeout=timeout,
        sleep=5,
        func=get_common_instancetypes,
        client=client,
    )
    sample = None
    try:
        for sample in sampler:
            if expected_state == "present" and sample:
                LOGGER.info(f"Common-instancetypes are present: {len(sample)} found")
                return sample
            elif expected_state == "absent" and not sample:
                LOGGER.info("Common-instancetypes are absent as expected")
                return []
    except TimeoutExpiredError:
        if expected_state == "present":
            LOGGER.error(f"Expected common-instancetypes to be present but found: {sample}")
        else:
            LOGGER.error(f"Expected common-instancetypes to be absent but found {len(sample)} instances")
        raise


@pytest.mark.polarion("CNV-61256")
def test_disable_common_instancetypes_deployment(
    hyperconverged_resource_scope_function,
    unprivileged_client,
    hco_spec,
):
    """
    Test Scenario 1: Disable Common-Instancetypes Deployment

    This test reproduces the scenario where users want to disable common-instancetypes
    deployment to use their own custom instancetypes instead.

    Test Steps:
    1. Verify common-instancetypes are deployed (default state)
    2. Edit HCO CR: set commonInstancetypesDeployment: Disabled
    3. Wait for HCO reconciliation
    4. Verify all common-instancetype resources are removed

    Expected: All common-instancetype resources are removed when disabled
    Bug Behavior: Previously, this field was not configurable

    Validates: CNV-61256 fix - users can disable common-instancetypes via HCO
    """
    # Step 1: Verify common-instancetypes exist initially
    initial_instancetypes = get_common_instancetypes(client=unprivileged_client)
    assert initial_instancetypes, (
        "Expected common-instancetypes to be present initially, "
        "but none were found. This is the default state."
    )
    LOGGER.info(f"Initial state: {len(initial_instancetypes)} common-instancetypes found")

    # Step 2-3: Disable common-instancetypes via HCO CR
    LOGGER.info("Disabling common-instancetypes deployment via HCO CR")
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {COMMON_INSTANCETYPES_DEPLOYMENT: DEPLOYMENT_DISABLED}
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
    ):
        # Step 4: Verify common-instancetypes are removed
        wait_for_common_instancetypes_state(
            client=unprivileged_client,
            expected_state="absent",
        )

        # Additional verification: check HCO spec reflects the change
        hyperconverged_resource_scope_function.instance.reload()
        actual_spec = hyperconverged_resource_scope_function.instance.to_dict()["spec"]
        assert actual_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT) == DEPLOYMENT_DISABLED, (
            f"HCO spec should have {COMMON_INSTANCETYPES_DEPLOYMENT}: {DEPLOYMENT_DISABLED}, "
            f"but got: {actual_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT)}"
        )

        LOGGER.info("Successfully disabled common-instancetypes deployment")

    # After context manager exits, verify restoration (common-instancetypes re-enabled)
    LOGGER.info("Verifying common-instancetypes are restored after test cleanup")
    wait_for_common_instancetypes_state(
        client=unprivileged_client,
        expected_state="present",
    )


@pytest.mark.polarion("CNV-61256")
def test_enable_common_instancetypes_deployment(
    hyperconverged_resource_scope_function,
    unprivileged_client,
):
    """
    Test Scenario 2: Enable Common-Instancetypes Deployment

    This test validates that common-instancetypes can be explicitly enabled
    after being disabled.

    Test Steps:
    1. Disable common-instancetypes first
    2. Verify common-instancetypes are removed
    3. Edit HCO CR: set commonInstancetypesDeployment: Enabled
    4. Wait for HCO reconciliation
    5. Verify common-instancetype resources are deployed

    Expected: Common-instancetype resources are deployed when enabled
    Bug Behavior: Previously, this field was not configurable

    Validates: CNV-61256 fix - users can enable common-instancetypes via HCO
    """
    # Step 1-2: First disable common-instancetypes
    LOGGER.info("First disabling common-instancetypes to set up test precondition")
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {COMMON_INSTANCETYPES_DEPLOYMENT: DEPLOYMENT_DISABLED}
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
    ):
        wait_for_common_instancetypes_state(
            client=unprivileged_client,
            expected_state="absent",
        )

        # Step 3-4: Now enable common-instancetypes
        LOGGER.info("Enabling common-instancetypes deployment via HCO CR")
        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "spec": {COMMON_INSTANCETYPES_DEPLOYMENT: DEPLOYMENT_ENABLED}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Step 5: Verify common-instancetypes are deployed
            instancetypes = wait_for_common_instancetypes_state(
                client=unprivileged_client,
                expected_state="present",
            )

            assert len(instancetypes) > 0, (
                "Expected common-instancetypes to be deployed when enabled, but none were found"
            )

            # Additional verification: check HCO spec reflects the change
            hyperconverged_resource_scope_function.instance.reload()
            actual_spec = hyperconverged_resource_scope_function.instance.to_dict()["spec"]
            assert actual_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT) == DEPLOYMENT_ENABLED, (
                f"HCO spec should have {COMMON_INSTANCETYPES_DEPLOYMENT}: {DEPLOYMENT_ENABLED}, "
                f"but got: {actual_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT)}"
            )

            LOGGER.info(f"Successfully enabled common-instancetypes deployment: {len(instancetypes)} found")


@pytest.mark.polarion("CNV-61256")
def test_common_instancetypes_deployment_default_behavior(
    hco_spec,
    unprivileged_client,
):
    """
    Test Scenario 3: Verify Default Behavior

    This test validates that the default behavior is to deploy common-instancetypes
    when no explicit configuration is provided.

    Test Steps:
    1. Check HCO CR for commonInstancetypesDeployment field
    2. Verify common-instancetypes are deployed
    3. Confirm default behavior is Enabled

    Expected: By default, common-instancetypes are deployed (Enabled)
    Bug Behavior: Previously, this field was not configurable

    Validates: CNV-61256 fix - default behavior is preserved (enabled)
    """
    # Step 1: Check HCO spec for the field
    deployment_setting = hco_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT)
    LOGGER.info(f"HCO {COMMON_INSTANCETYPES_DEPLOYMENT} setting: {deployment_setting}")

    # Step 2: Verify common-instancetypes are deployed
    instancetypes = get_common_instancetypes(client=unprivileged_client)
    assert instancetypes, (
        "Expected common-instancetypes to be deployed by default, but none were found. "
        "Default behavior should be Enabled."
    )
    LOGGER.info(f"Default state verified: {len(instancetypes)} common-instancetypes found")

    # Step 3: Verify default is Enabled (either explicitly set or implicit default)
    # If the field is not set, the default behavior should be Enabled
    if deployment_setting is not None:
        assert deployment_setting == DEPLOYMENT_ENABLED, (
            f"Expected default {COMMON_INSTANCETYPES_DEPLOYMENT} to be {DEPLOYMENT_ENABLED}, "
            f"but got: {deployment_setting}"
        )
        LOGGER.info(f"Default setting is explicitly {DEPLOYMENT_ENABLED}")
    else:
        # Field not set, but instancetypes exist, so default behavior is Enabled
        LOGGER.info(f"Field {COMMON_INSTANCETYPES_DEPLOYMENT} not explicitly set, but default behavior is Enabled")


@pytest.mark.polarion("CNV-61256")
def test_common_instancetypes_deployment_persistence(
    hyperconverged_resource_scope_function,
    unprivileged_client,
):
    """
    Test Scenario 4: Verify Setting Persistence Across Reconciliation

    This test validates that the commonInstancetypesDeployment setting persists
    across HCO reconciliation cycles.

    Test Steps:
    1. Set commonInstancetypesDeployment: Disabled
    2. Verify common-instancetypes are removed
    3. Trigger HCO reconciliation by updating an unrelated field
    4. Verify common-instancetypes remain disabled
    5. Verify HCO spec still has Disabled setting

    Expected: Setting persists across reconciliation cycles
    Bug Behavior: Previously, this field was not configurable

    Validates: CNV-61256 fix - setting persists across HCO reconciliation
    """
    # Step 1-2: Disable common-instancetypes
    LOGGER.info("Disabling common-instancetypes and verifying persistence")
    with ResourceEditorValidateHCOReconcile(
        patches={
            hyperconverged_resource_scope_function: {
                "spec": {COMMON_INSTANCETYPES_DEPLOYMENT: DEPLOYMENT_DISABLED}
            }
        },
        list_resource_reconcile=[SSP],
        wait_for_reconcile_post_update=True,
    ):
        wait_for_common_instancetypes_state(
            client=unprivileged_client,
            expected_state="absent",
        )

        # Step 3: Trigger reconciliation by updating an unrelated field (e.g., add/update annotation)
        LOGGER.info("Triggering HCO reconciliation to test persistence")
        current_annotations = (
            hyperconverged_resource_scope_function.instance.metadata.get("annotations", {}).copy()
        )
        test_annotation = {"test-persistence-annotation": "test-value"}
        current_annotations.update(test_annotation)

        with ResourceEditorValidateHCOReconcile(
            patches={
                hyperconverged_resource_scope_function: {
                    "metadata": {"annotations": current_annotations}
                }
            },
            list_resource_reconcile=[SSP],
            wait_for_reconcile_post_update=True,
        ):
            # Step 4-5: Verify common-instancetypes remain disabled
            hyperconverged_resource_scope_function.instance.reload()
            actual_spec = hyperconverged_resource_scope_function.instance.to_dict()["spec"]

            assert actual_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT) == DEPLOYMENT_DISABLED, (
                f"Expected {COMMON_INSTANCETYPES_DEPLOYMENT} to persist as {DEPLOYMENT_DISABLED}, "
                f"but got: {actual_spec.get(COMMON_INSTANCETYPES_DEPLOYMENT)}"
            )

            # Verify instancetypes are still absent
            instancetypes = get_common_instancetypes(client=unprivileged_client)
            assert not instancetypes, (
                f"Expected common-instancetypes to remain disabled after reconciliation, "
                f"but found {len(instancetypes)} instances"
            )

            LOGGER.info("Setting persisted successfully across HCO reconciliation")
