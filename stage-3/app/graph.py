"""Requirement edges between the packages one deployment runs (stage 3, ruling P1, P9).

A package requires another on a deployment when the release of the version the
deployment runs lists it, whether or not the requirement holds (P1). A package is
top-level when no other package the deployment runs requires it. `via` of a
package: the top-level packages that reach it along requirements, itself included
when top-level, by name in package order. Cycles are allowed (P9): a package on a
cycle is required by another, so it is not top-level.
"""


def via_map(packages, requirements):
    """packages: {(eco, name): version key}; requirements(pkg, ver) -> ((pkg, range), ...).
    Returns {(eco, name): [top-level names that reach it]} for every package run."""
    edges = {}
    required = set()
    for pkg, ver in packages.items():
        out = [q for q, _rng in requirements(pkg, ver) if q in packages and q != pkg]
        edges[pkg] = out
        required.update(out)
    reached = {pkg: [] for pkg in packages}
    for top in sorted(p for p in packages if p not in required):
        seen = {top}
        stack = [top]
        while stack:
            p = stack.pop()
            reached[p].append(top[1])
            for q in edges[p]:
                if q not in seen:
                    seen.add(q)
                    stack.append(q)
    for names in reached.values():
        names.sort()
    return reached
