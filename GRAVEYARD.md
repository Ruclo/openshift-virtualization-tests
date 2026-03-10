# GRAVEYARD - Test Generation Lessons Learned

This file documents mistakes made during automated test generation and how to avoid them.
It is read during the exploration phase to prevent repeating past errors.

---

## Entry: HCO CommonInstancetypesDeployment field name and value type

**Category**: ResourceError
**Date**: 2026-03-10
**Test**: tests/install_upgrade_operators/common_instancetypes_deployment/test_common_instancetypes_deployment.py::TestCommonInstancetypesDeployment::test_disable_common_instancetypes

### What Went Wrong
The STP described the HCO field as `commonInstancetypesDeployment` accepting string values `Enabled`/`Disabled`. The generated code used `{"spec": {"commonInstancetypesDeployment": "Disabled"}}` to patch HCO. This was wrong in two ways:

1. The CRD JSON key uses an uppercase `C`: `CommonInstancetypesDeployment` (not `commonInstancetypesDeployment`)
2. The field is an **object** with a boolean `enabled` sub-field, not a string. The correct value is `{"enabled": False}`, not `"Disabled"`.

The HCO accepted the patch silently (unknown fields are ignored), HCO reconciliation reported success, but instancetypes were never removed because the wrong field was set.

### Wrong Code
```python
COMMON_INSTANCETYPES_DEPLOYMENT = "commonInstancetypesDeployment"
# ...
patches={hco_resource: {"spec": {COMMON_INSTANCETYPES_DEPLOYMENT: "Disabled"}}}
```

### Correct Code
```python
COMMON_INSTANCETYPES_DEPLOYMENT_KEY = "CommonInstancetypesDeployment"
COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED_SPEC = {COMMON_INSTANCETYPES_DEPLOYMENT_KEY: {"enabled": False}}
# ...
patches={hco_resource: {"spec": COMMON_INSTANCETYPES_DEPLOYMENT_DISABLED_SPEC}}
```

### Lesson Learned
STP documents may describe API fields inaccurately. The CRD schema is the source of truth. Always verify the exact field name and type using `kubectl explain <resource>.spec.<field>` before generating patches. HCO silently ignores unknown spec fields, so a successful reconciliation does NOT confirm the field was applied correctly.

### How to Avoid
Before generating HCO patch code, ALWAYS run `kubectl explain hyperconverged.spec.<FieldName>` to verify: (1) the exact JSON key name (case-sensitive), (2) the field type (string, boolean, object), and (3) the sub-field structure if it's an object. Do NOT trust field names or value formats from STP documents without CRD verification.

---
