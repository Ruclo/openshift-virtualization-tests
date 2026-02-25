import pytest

from tests.virt.cluster.common_templates.utils import (
    get_matrix_os_golden_image_data_source,
    matrix_os_vm_from_template,
)
from tests.virt.utils import get_data_volume_template_dict_with_default_storage_class


@pytest.fixture(scope="class")
def windows_ga_golden_image_data_source(admin_client, golden_images_namespace, windows_os_matrix__class__):
    yield from get_matrix_os_golden_image_data_source(
        admin_client=admin_client,
        golden_images_namespace=golden_images_namespace,
        os_matrix=windows_os_matrix__class__,
    )


@pytest.fixture(scope="class")
def windows_ga_vm(
    unprivileged_client,
    namespace,
    windows_os_matrix__class__,
    windows_ga_golden_image_data_source,
    modern_cpu_for_migration,
):
    return matrix_os_vm_from_template(
        unprivileged_client=unprivileged_client,
        namespace=namespace,
        os_matrix=windows_os_matrix__class__,
        data_source_object=windows_ga_golden_image_data_source,
        data_volume_template=get_data_volume_template_dict_with_default_storage_class(
            data_source=windows_ga_golden_image_data_source,
        ),
        cpu_model=modern_cpu_for_migration,
    )
