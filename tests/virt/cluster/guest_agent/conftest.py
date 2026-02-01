"""
Conftest for guest_agent tests.

Imports fixtures from common_templates to make them available for guest agent tests.
"""

import pytest

# Import Windows OS fixtures from common_templates
pytest_plugins = ["tests.virt.cluster.common_templates.conftest"]
