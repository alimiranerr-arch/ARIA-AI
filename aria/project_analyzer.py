"""Static multi-file project inspection and local Python dependency mapping."""
from __future__ import annotations

import ast
from pathlib import PurePosixPath
from typing import Any

from aria.development_assistant import analyze_development_task


def _module_name(path: str) -> str | None:
    normalized = path.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if pure.suffix != ".py":
        return None
    parts = list(pure.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    if not parts or any(not part.isidentifier() for part in parts):
        return None
    return ".".join(parts)


def _python_imports(source: str) -> list[tuple[str, str | None]]:
    """Return (module, imported-name) pairs from Python syntax only."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    found: list[tuple[str, str | None]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((alias.name, None) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported_names = [alias.name for alias in node.names if alias.name != "*"]
            if imported_names:
                found.extend((node.module, name) for name in imported_names)
            else:
                found.append((node.module, None))
    return found



def _circular_dependency_groups(edges: list[dict[str, str]]) -> list[list[str]]:
    """Return strongly connected file groups that contain an import cycle."""
    graph: dict[str, set[str]] = {}
    for edge in edges:
        graph.setdefault(edge["source"], set()).add(edge["target"])
        graph.setdefault(edge["target"], set())

    index = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    groups: list[list[str]] = []

    def visit(node: str) -> None:
        nonlocal index
        indices[node] = lowlinks[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)

        for neighbor in sorted(graph[node]):
            if neighbor not in indices:
                visit(neighbor)
                lowlinks[node] = min(lowlinks[node], lowlinks[neighbor])
            elif neighbor in on_stack:
                lowlinks[node] = min(lowlinks[node], indices[neighbor])

        if lowlinks[node] == indices[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.remove(member)
                component.append(member)
                if member == node:
                    break
            if len(component) > 1:
                groups.append(sorted(component))

    for node in sorted(graph):
        if node not in indices:
            visit(node)
    return sorted(groups)



def analyze_project_files(files: dict[str, str]) -> dict[str, Any]:
    """Analyze a mapping of relative file paths to source text without execution.

    Local dependency edges are inferred only from resolvable absolute Python
    imports. Relative imports and dynamic imports are intentionally not guessed.
    """
    if not isinstance(files, dict):
        raise TypeError("files must be a dict mapping paths to source strings")
    for path, source in files.items():
        if not isinstance(path, str) or not path.strip():
            raise ValueError("each file path must be a non-empty string")
        if not isinstance(source, str):
            raise TypeError(f"source for {path!r} must be a string")

    module_to_path: dict[str, str] = {}
    for path in files:
        module = _module_name(path)
        if module:
            module_to_path[module] = path

    analyses: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []
    unresolved: list[dict[str, str]] = []

    for path, source in files.items():
        analyses[path] = analyze_development_task(source, filename=path)
        if not path.endswith(".py"):
            continue
        for imported_module, imported_name in _python_imports(source):
            candidates = [imported_module]
            if imported_name:
                candidates.insert(0, f"{imported_module}.{imported_name}")
            target = next((module_to_path[name] for name in candidates if name in module_to_path and module_to_path[name] != path), None)
            if target:
                edge = {"source": path, "target": target, "import": imported_module if not imported_name else f"{imported_module}.{imported_name}"}
                if not any(existing["source"] == path and existing["target"] == target for existing in edges):
                    edges.append(edge)
            elif imported_module.split(".")[0] in {name.split(".")[0] for name in module_to_path}:
                unresolved.append({"source": path, "import": imported_module})

    return {
        "file_count": len(files),
        "files": analyses,
        "local_dependencies": edges,
        "circular_dependencies": _circular_dependency_groups(edges),
        "unresolved_local_imports": unresolved,
        "execution_performed": False,
        "dependency_scope": "absolute Python imports only; relative and dynamic imports are not resolved",
    }
