# GRAVEYARD - Test Generation Lessons Learned

This file documents mistakes made during automated test generation and how to avoid them.
It is read during the exploration phase to prevent repeating past errors.

---

## Entry: Unused imports generated for types only used in fixtures

**Category**: ImportError
**Date**: 2026-03-10
**Test**: tests/install_upgrade_operators/common_instancetypes_deployment/test_common_instancetypes_deployment.py

### What Went Wrong
The test file imported `VirtualMachineClusterPreference` and the conftest imported `wait_for_hco_conditions`, but neither was used in their respective files. The test file only needed `VirtualMachineClusterPreference` conceptually (the conftest fixture handles preferences), and the conftest only needed `ResourceEditorValidateHCOReconcile` (not `wait_for_hco_conditions`). Ruff flagged these as unused imports (F401).

### Wrong Code
```python
# In test file:
from ocp_resources.virtual_machine_cluster_preference import (
    VirtualMachineClusterPreference,
)

# In conftest:
from utilities.hco import (
    ResourceEditorValidateHCOReconcile,
    wait_for_hco_conditions,
)
```

### Correct Code
```python
# In test file: removed VirtualMachineClusterPreference import entirely

# In conftest:
from utilities.hco import (
    ResourceEditorValidateHCOReconcile,
)
```

### Lesson Learned
Only import symbols that are directly referenced in the file. If a type is only used in a fixture (conftest), import it there, not in the test file. If a utility function is only used transitively (e.g., called inside ResourceEditorValidateHCOReconcile), don't import it separately.

### How to Avoid
Before finalizing imports, verify every imported name is actually used in the file. If a resource type is only needed by a fixture, keep its import in conftest.py only.

---

## Entry: No cluster available for runtime test execution

**Category**: ResourceError
**Date**: 2026-03-10
**Test**: tests/install_upgrade_operators/common_instancetypes_deployment/test_common_instancetypes_deployment.py

### What Went Wrong
The CI environment did not have a KUBECONFIG set or a cluster available. The repository's root conftest.py calls `cache_admin_client()` at import time (via `utilities/constants.py` -> `get_cluster_architecture()`), which fails with `ConfigException: Invalid kube-config file. No configuration found.` This prevents even `--collect-only` from working without a live cluster.

### Wrong Code
```python
# No code fix needed - this is an infrastructure constraint
```

### Correct Code
```python
# No code fix needed - tests require a live cluster with KUBECONFIG set
```

### Lesson Learned
This test repository requires a live OpenShift cluster connection even for test collection. The root conftest.py performs cluster introspection at import time. Test validation without a cluster is limited to syntax checking, pyright, and ruff.

### How to Avoid
When running Phase 6 (test-heal), ensure KUBECONFIG is set and points to a live OpenShift cluster with OpenShift Virtualization installed. If no cluster is available, Phase 6 cannot execute runtime validation.

---
