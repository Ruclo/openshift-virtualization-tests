# Software Test Description (STD)

## Feature: CommonInstancetypesDeployment Configuration in HCO

**STP Reference:** `_stp_input.md`
**Jira ID:** CNV-61256 (Feature), CNV-59564 (Bug Fix)
**PR Reference:** [kubevirt/hyperconverged-cluster-operator#3471](https://github.com/kubevirt/hyperconverged-cluster-operator/pull/3471)
**Generated:** 2026-03-04

---

## Summary

This STD covers automated tests for the CommonInstancetypesDeployment configuration feature in the HyperConverged Cluster Operator (HCO). The feature introduces a new configurable field `spec.commonInstancetypesDeployment` that allows users to enable or disable the deployment of common instancetypes (predefined VM sizes bundled with OpenShift Virtualization).

**Test Coverage:**
- Enable/disable common-instancetypes deployment via HCO configuration
- Verify default behavior (enabled by default)
- Validate setting persistence across HCO reconciliation
- Confirm setting preservation through CNV upgrades

**Test Files:**
- `tests/hco/common_instancetypes_deployment/test_common_instancetypes_deployment.py` - Core configuration and upgrade tests

---

## Test Files

### File: `tests/hco/common_instancetypes_deployment/test_common_instancetypes_deployment.py`

```python
"""
CommonInstancetypesDeployment Configuration Tests

STP Reference: _stp_input.md
Jira: CNV-61256, CNV-59564

This module contains tests for the CommonInstancetypesDeployment configuration
feature in HyperConverged Cluster Operator (HCO). The feature allows users to
enable or disable the deployment of common instancetypes (bundled VM instance
type definitions).
"""

import pytest


class TestCommonInstancetypesDeploymentConfiguration:
    """
    Tests for CommonInstancetypesDeployment configuration in HCO.

    Markers:
        - gating (for P0 tests)

    Preconditions:
        - HyperConverged Cluster Operator (HCO) installed
        - OpenShift Virtualization operator running
    """

    def test_disable_common_instancetypes(self):
        """
        Test that setting CommonInstancetypesDeployment to Disabled removes common-instancetypes.

        Markers:
            - gating

        Preconditions:
            - Fresh CNV installation with common-instancetypes deployed (default state)
            - Common-instancetype cluster resources exist

        Steps:
            1. Verify common-instancetype cluster resources are deployed
            2. Edit HCO CR: set spec.commonInstancetypesDeployment to "Disabled"
            3. Wait for HCO reconciliation to complete
            4. Check for common-instancetype cluster resources

        Expected:
            - All common-instancetype cluster resources are removed
        """
        pass

    def test_enable_common_instancetypes(self):
        """
        Test that setting CommonInstancetypesDeployment to Enabled deploys common-instancetypes.

        Markers:
            - gating

        Preconditions:
            - Common-instancetypes deployment is disabled
            - Common-instancetype cluster resources do NOT exist

        Steps:
            1. Verify common-instancetype cluster resources are not deployed
            2. Edit HCO CR: set spec.commonInstancetypesDeployment to "Enabled"
            3. Wait for HCO reconciliation to complete
            4. Check for common-instancetype cluster resources

        Expected:
            - Common-instancetype cluster resources are deployed
        """
        pass

    def test_default_behavior_enables_instancetypes(self):
        """
        Test that CommonInstancetypesDeployment defaults to Enabled when not explicitly set.

        Markers:
            - gating

        Preconditions:
            - Fresh CNV installation
            - HCO CR does not have spec.commonInstancetypesDeployment field set

        Steps:
            1. Install CNV without setting spec.commonInstancetypesDeployment
            2. Check HCO CR status
            3. Verify common-instancetype cluster resources are deployed

        Expected:
            - Common-instancetype cluster resources are deployed (default is Enabled)
        """
        pass

    def test_setting_persists_across_reconciliation(self):
        """
        Test that CommonInstancetypesDeployment setting persists across HCO reconciliations.

        Preconditions:
            - HCO CR has spec.commonInstancetypesDeployment set to "Disabled"
            - Common-instancetype cluster resources do NOT exist

        Steps:
            1. Set spec.commonInstancetypesDeployment to "Disabled"
            2. Verify common-instancetypes are not deployed
            3. Trigger HCO reconciliation by editing another field in HCO CR
            4. Wait for reconciliation to complete
            5. Verify common-instancetype cluster resources still do not exist

        Expected:
            - Common-instancetypes remain disabled after reconciliation
        """
        pass


class TestCommonInstancetypesDeploymentUpgrade:
    """
    Tests for CommonInstancetypesDeployment setting preservation during upgrades.

    Preconditions:
        - HyperConverged Cluster Operator (HCO) installed
        - spec.commonInstancetypesDeployment set to "Disabled"
        - Common-instancetype cluster resources do NOT exist
    """

    def test_disabled_setting_preserved_after_upgrade(self):
        """
        Test that CommonInstancetypesDeployment setting is preserved after CNV upgrade.

        Preconditions:
            - CNV installed with spec.commonInstancetypesDeployment set to "Disabled"
            - Common-instancetypes are not deployed
            - CNV upgrade available

        Steps:
            1. Disable common-instancetypes (set spec.commonInstancetypesDeployment to "Disabled")
            2. Verify common-instancetypes are not deployed
            3. Upgrade CNV to the next available version
            4. Wait for upgrade to complete
            5. Verify spec.commonInstancetypesDeployment setting in HCO CR
            6. Verify common-instancetype cluster resources still do not exist

        Expected:
            - spec.commonInstancetypesDeployment setting equals "Disabled" after upgrade
        """
        pass
```

---

### File: `tests/hco/common_instancetypes_deployment/conftest.py`

```python
"""
Fixtures for CommonInstancetypesDeployment tests.

This module provides shared fixtures for testing the CommonInstancetypesDeployment
configuration feature in HCO.
"""

import pytest


@pytest.fixture()
def hco_with_default_instancetypes():
    """
    HyperConverged CR with default CommonInstancetypesDeployment (enabled).

    Yields:
        HyperConverged: HCO CR object with common-instancetypes deployed
    """
    pass


@pytest.fixture()
def hco_with_disabled_instancetypes():
    """
    HyperConverged CR with CommonInstancetypesDeployment disabled.

    Yields:
        HyperConverged: HCO CR object with spec.commonInstancetypesDeployment set to "Disabled"
    """
    pass


@pytest.fixture()
def hco_with_enabled_instancetypes():
    """
    HyperConverged CR with CommonInstancetypesDeployment enabled.

    Yields:
        HyperConverged: HCO CR object with spec.commonInstancetypesDeployment set to "Enabled"
    """
    pass


@pytest.fixture()
def common_instancetype_resources():
    """
    List of common-instancetype cluster resources.

    Returns:
        list: List of VirtualMachineClusterInstancetype resource names expected to be deployed
    """
    pass
```

---

## Test Coverage Summary

| Test File                                      | Test Class                                        | Test Count | Priority | Tier |
| ---------------------------------------------- | ------------------------------------------------- | ---------- | -------- | ---- |
| `test_common_instancetypes_deployment.py`      | `TestCommonInstancetypesDeploymentConfiguration`  | 4          | P0, P1   | T1   |
| `test_common_instancetypes_deployment.py`      | `TestCommonInstancetypesDeploymentUpgrade`        | 1          | P2       | T2   |
| **Total**                                      |                                                   | **5**      |          |      |

---

## Requirements-to-Tests Traceability

| Requirement ID | Requirement Summary              | Test Method                                      | Priority |
| :------------- | :------------------------------- | :----------------------------------------------- | :------- |
| CNV-61256      | Disable instancetypes            | `test_disable_common_instancetypes`              | P0       |
| CNV-61256      | Enable instancetypes             | `test_enable_common_instancetypes`               | P0       |
| CNV-61256      | Default behavior                 | `test_default_behavior_enables_instancetypes`    | P0       |
| CNV-61256      | Persistence across reconciliation | `test_setting_persists_across_reconciliation`    | P1       |
| CNV-61256      | Upgrade compatibility            | `test_disabled_setting_preserved_after_upgrade`  | P2       |

---

## Test Scenarios Mapped from STP

### Tier 1 (Functional Tests)

**Scenario 1: Disable Common-Instancetypes**
- **Mapped to:** `test_disable_common_instancetypes`
- **Priority:** P0
- **Markers:** `gating`

**Scenario 2: Enable Common-Instancetypes**
- **Mapped to:** `test_enable_common_instancetypes`
- **Priority:** P0
- **Markers:** `gating`

**Scenario 3: Default Behavior**
- **Mapped to:** `test_default_behavior_enables_instancetypes`
- **Priority:** P0
- **Markers:** `gating`

**Scenario 4: Setting Persistence**
- **Mapped to:** `test_setting_persists_across_reconciliation`
- **Priority:** P1
- **Markers:** None (standard functional test)

### Tier 2 (E2E Tests)

**Scenario 5: Upgrade with Disabled Setting**
- **Mapped to:** `test_disabled_setting_preserved_after_upgrade`
- **Priority:** P2
- **Markers:** None (upgrade test)

---

## Checklist

- [x] All STP scenarios covered (5 scenarios → 5 tests)
- [x] Each test verifies ONE thing
- [x] No negative tests needed (all scenarios are positive validation)
- [x] Markers documented (gating for P0 tests)
- [x] Tests grouped in logical classes
- [x] Shared preconditions in class docstrings
- [x] Test-specific preconditions in test docstrings
- [x] Clear Steps and Expected sections
- [x] Test methods contain only `pass`
- [x] Module docstring with STP reference
- [x] Fixtures file included for shared setup
- [x] All code in properly fenced Python blocks
- [x] Single markdown output file
- [x] Coverage summary table included

---

## Notes for Implementation

### Common Instancetype Resources

The tests will need to verify the presence or absence of `VirtualMachineClusterInstancetype` and `VirtualMachineClusterPreference` resources. These are cluster-scoped resources managed by the SSP (Scheduling, Scale and Performance) operator based on HCO configuration.

### HCO Reconciliation

Tests should use appropriate timeout and polling mechanisms to wait for HCO reconciliation to complete after modifying the CR. The HCO status conditions should be checked to ensure reconciliation succeeded.

### Field Values

The `spec.commonInstancetypesDeployment` field accepts the following values:
- `"Enabled"` - Deploy common-instancetypes (default)
- `"Disabled"` - Remove common-instancetypes

### Upgrade Testing

The upgrade test (Scenario 5) is marked as Tier 2 and may require special infrastructure or CI pipeline configuration to execute CNV upgrades.

---

## Dependencies

- HyperConverged Cluster Operator (HCO)
- SSP (Scheduling, Scale and Performance) operator
- OpenShift Virtualization operator
- `VirtualMachineClusterInstancetype` and `VirtualMachineClusterPreference` CRDs

---

## References

- **PR:** [kubevirt/hyperconverged-cluster-operator#3471](https://github.com/kubevirt/hyperconverged-cluster-operator/pull/3471)
- **Jira Bug:** [CNV-59564](https://issues.redhat.com/browse/CNV-59564)
- **Jira Feature:** [CNV-61256](https://issues.redhat.com/browse/CNV-61256)
- **STP:** `_stp_input.md`
