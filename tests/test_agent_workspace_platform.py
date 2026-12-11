import os

import pytest

from aria.agent_workspace import WorkspaceTools


def test_workspace_platform_contract(tmp_path):
    if os.name == "nt":
        with pytest.raises(RuntimeError, match="POSIX O_DIRECTORY and O_NOFOLLOW"):
            WorkspaceTools(tmp_path / "workspace")
        return

    workspace = WorkspaceTools(tmp_path / "workspace")
    try:
        result = workspace.list_files({})
        assert result == {"path": ".", "entries": [], "truncated": False}
    finally:
        workspace.close()
