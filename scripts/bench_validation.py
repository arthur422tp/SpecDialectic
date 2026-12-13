#!/usr/bin/env python3
"""Microbenchmark: duplicate-item detection kernel.

Compares the previous nested scan against the signature-map approach used by
`validate_domain_patch`. For large drafts the map is typically ~100× faster for
this kernel (full validate still pays pydantic／field-check costs).
"""

from __future__ import annotations

from time import perf_counter

from discovery.domain import RequirementItem
from discovery.validation import canonical


def _item(index: int) -> RequirementItem:
    return RequirementItem(
        id=f"item-{index}",
        category="context",
        content=f"unique content {index}",
        source="ai",
        evidence_ids=("m0",),
    )


def naive_batch(items: list[RequirementItem], candidates: list[RequirementItem]) -> int:
    """Previous O(n·m) duplicate scan shape."""
    hits = 0
    working = list(items)
    for candidate in candidates:
        if any(
            prior.id != candidate.id
            and prior.category == candidate.category
            and canonical(prior.content) == canonical(candidate.content)
            for prior in working
        ):
            hits += 1
            continue
        working.append(candidate)
    return hits


def indexed_batch(items: list[RequirementItem], candidates: list[RequirementItem]) -> int:
    """Current signature-map shape."""
    hits = 0
    signatures = {(item.category, canonical(item.content)): item.id for item in items}
    for candidate in candidates:
        key = (candidate.category, canonical(candidate.content))
        owner = signatures.get(key)
        if owner is not None and owner != candidate.id:
            hits += 1
            continue
        signatures[key] = candidate.id
    return hits


def main() -> None:
    n = 800
    m = 400
    items = [_item(i) for i in range(n)]
    # Half unique, half deliberate duplicates of early items.
    candidates = [
        RequirementItem(
            id=f"new-{i}",
            category="context",
            content=(f"unique content {i}" if i % 2 == 0 else f"brand-new {i}"),
            source="ai",
            evidence_ids=("m1",),
        )
        for i in range(m)
    ]

    started = perf_counter()
    naive_hits = naive_batch(items, candidates)
    naive = perf_counter() - started

    started = perf_counter()
    indexed_hits = indexed_batch(items, candidates)
    indexed = perf_counter() - started

    assert naive_hits == indexed_hits
    speedup = naive / indexed if indexed else float("inf")
    print(f"draft_items={n} candidates={m} duplicate_hits={indexed_hits}")
    print(f"naive_scan={naive:.4f}s")
    print(f"indexed_map={indexed:.6f}s")
    print(f"speedup={speedup:.1f}x")


if __name__ == "__main__":
    main()
