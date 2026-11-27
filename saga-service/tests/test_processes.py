import subprocess
import sys

import pytest

@pytest.mark.parametrize("module", ["src.engine.worker", "src.webhooks.relay",
    "src.webhooks.worker"])
def test_each_process_can_resolve_all_tables_on_its_own(module):
    # these processes never import the API, so each must load every foreign key target itself
    code = f"import {module}; from src.utils.db import Base; Base.metadata.sorted_tables"
    subprocess.run([sys.executable, "-c", code], check=True)
