"""Estimate downstream file impact from static local dependency edges."""
from __future__ import annotations

from collections import deque
from typing import Any

from aria.project_analyzer import analyze_project_files


def analyze_change_impact(
    files: dict[str, str],
    changed_paths: list[str] | tuple[str, ...] | set[str],
) -> dict[str, Any]:
    """Find direct and transitive dependents of changed project files.

    A file A depends on B when A imports B. Changing B may therefore affect A.
    The report is a conservative graph estimate, not a proof of runtime impact.
    """
    if not isinstance(changed_paths, (list, tuple, set)):
        raise TypeError("changed_paths must be a list, tuple, or set of paths")
    if any(not isinstance(path, str) or not path.strip() for path in changed_paths):
        raise ValueError("each changed path must be a non-empty string")

    normalized_changed = sorted(set(changed_paths))
    analysis = analyze_project_files(files)
    known_paths = set(files)
    unknown_paths = [path for path in normalized_changed if path not in known_paths]
    valid_changed = [path for path in normalized_changed if path in known_paths]

    reverse_graph: dict[str, set[str]] = {path: set() for path in files}
    for edge in analysis["local_dependencies"]:
        reverse_graph.setdefault(edge["target"], set()).add(edge["source"])

    per_file: dict[str, dict[str, Any]] = {}
    all_affected: set[str] = set()

    for changed in valid_changed:
        distances = {changed: 0}
        queue = deque([changed])
        while queue:
            current = queue.popleft()
            for dependent in sorted(reverse_graph.get(current, set())):
                if dependent not in distances:
                    distances[dependent] = distances[current] + 1
                    queue.append(dependent)

        direct = sorted(path for path, distance in distances.items() if distance == 1)
        transitive = sorted(path for path, distance in distances.items() if distance > 1)
        all_affected.update(direct)
        all_affected.update(transitive)
        per_file[changed] = {
            "direct_dependents": direct,
            "transitive_dependents": transitive,
            "affected_files": sorted(direct + transitive),
            "dependency_distance": {
                path: distances[path] for path in sorted(distances) if path != changed
            },
        }

    return {
        "changed_files": valid_changed,
        "unknown_changed_files": unknown_paths,
        "per_changed_file": per_file,
        "affected_files": sorted(all_affected),
        "affected_file_count": len(all_affected),
        "dependency_scope": analysis["dependency_scope"],
        "execution_performed": False,
        "limitations": [
            "Impact is inferred from static dependency edges, not runtime behavior.",
            "Only resolvable absolute Python imports are currently mapped.",
            "Relative, dynamic, plugin, configuration, and external API dependencies are not included.",
            "A listed dependent may not be behaviorally affected; an unlisted file may still be affected indirectly.",
        ],
    }
