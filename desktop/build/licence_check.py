"""Build guard: fail if any installed package that ships inside Inkling is licensed only under the GPL or AGPL.

    python build/licence_check.py <build-only package> ...

Reads each package's licence from its metadata (the SPDX License-Expression, the License field and the trove
classifiers), so packages that pip-licenses shows as UNKNOWN are checked too. A package passes if at least one of its
licence options is not (A)GPL: "LGPL-3.0-only OR GPL-2.0-only" and "Apache-2.0; GPLv2" pass, "GPL-3.0" fails.
"""
import re
import sys
from importlib.metadata import distributions

COPYLEFT = re.compile(r"\bA?GPL|Affero|(?<!Lesser )(?<!Library )General Public License", re.I)
LESSER = re.compile(r"LGPL|Lesser General Public|Library General Public|Library or Lesser", re.I)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def options(meta) -> list:
    expr = meta.get("License-Expression") or ""
    if expr:
        return [o.strip(" ()") for o in re.split(r"\s+OR\s+", expr)]
    found = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    found = [c for c in found if c not in ("OSI Approved", "Other/Proprietary License")] or found
    text = (meta.get("License") or "").strip()
    if not found and text and len(text) < 200:
        found = [text]
    return found


def copyleft(option: str) -> bool:
    return bool(COPYLEFT.search(option)) and not LESSER.search(option)


def main(build_only) -> int:
    skip = {norm(n) for n in build_only}
    bad, unknown = [], []
    for dist in distributions():
        name = dist.metadata.get("Name") or "?"
        if norm(name) in skip:
            continue
        opts = options(dist.metadata)
        if not opts:
            unknown.append(name)
        elif all(copyleft(o) for o in opts):
            bad.append(f"{name} {dist.version}: {' / '.join(opts)}")
    if unknown:
        print("Licence not stated in metadata (check by hand if new):", ", ".join(sorted(unknown)))
    if bad:
        print("These packages are GPL/AGPL-only and can't be bundled into a closed-source product:")
        print("\n".join("  " + b for b in sorted(bad)))
        return 1
    print("Licence check passed: nothing bundled is GPL/AGPL-only.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
