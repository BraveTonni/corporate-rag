"""Remove a stale setuptools entry from pip's vendored CycloneDX SBOM.

pip ships ``pip/_vendor/bom.cdx.json`` describing the provenance of its
vendored libraries. It still references setuptools 70.3.0 even when setuptools
is not installed; Trivy treats that reference as an installed distribution and
reports CVE-2025-47273. Remove only the stale component and its dependency
references, leaving the rest of pip's SBOM intact.
"""

import json
import re
from pathlib import Path

SBOM_PATH = Path("/usr/local/lib/python3.13/site-packages/pip/_vendor/bom.cdx.json")
FIXED_VERSION = (78, 1, 1)
_VERSION_RE = re.compile(r"^\d+(?:\.\d+)*")


def _version_tuple(value: object) -> tuple[int, ...]:
    if not isinstance(value, str):
        return ()
    match = _VERSION_RE.match(value)
    if match is None:
        return ()
    return tuple(int(part) for part in match.group(0).split("."))


def main() -> None:
    if not SBOM_PATH.is_file():
        return

    document = json.loads(SBOM_PATH.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        return

    components = document.get("components")
    if not isinstance(components, list):
        return

    stale_refs: set[str] = set()
    kept_components: list[object] = []
    for component in components:
        if not isinstance(component, dict):
            kept_components.append(component)
            continue
        name = component.get("name")
        version = _version_tuple(component.get("version"))
        if name == "setuptools" and version and version < FIXED_VERSION:
            ref = component.get("bom-ref")
            if isinstance(ref, str):
                stale_refs.add(ref)
            continue
        kept_components.append(component)

    if not stale_refs:
        return

    document["components"] = kept_components
    dependencies = document.get("dependencies")
    if isinstance(dependencies, list):
        kept_dependencies: list[object] = []
        for dependency in dependencies:
            if not isinstance(dependency, dict):
                kept_dependencies.append(dependency)
                continue
            ref = dependency.get("ref")
            if ref in stale_refs:
                continue
            depends_on = dependency.get("dependsOn")
            if isinstance(depends_on, list):
                dependency["dependsOn"] = [item for item in depends_on if item not in stale_refs]
            kept_dependencies.append(dependency)
        document["dependencies"] = kept_dependencies

    SBOM_PATH.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
