"""Monotonically match freshly extracted frames to an older capture frame set."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def embedding(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        value = np.asarray(image.convert("RGB").resize((48, 84)), dtype=np.float32) / 255.0
    value = value.reshape(-1)
    return (value - value.mean()) / max(float(value.std()), 1e-6)


def monotonic_match(cost: np.ndarray) -> list[int]:
    fresh_count, reference_count = cost.shape
    if reference_count < fresh_count:
        raise ValueError("reference frame set must be at least as large as fresh frame set")
    dynamic = np.full_like(cost, np.inf)
    parent = np.full(cost.shape, -1, dtype=np.int32)
    dynamic[0] = cost[0]
    for fresh_index in range(1, fresh_count):
        best_value = np.inf
        best_index = -1
        for reference_index in range(reference_count):
            previous = reference_index - 1
            if previous >= 0 and dynamic[fresh_index - 1, previous] < best_value:
                best_value = dynamic[fresh_index - 1, previous]
                best_index = previous
            if best_index >= 0:
                dynamic[fresh_index, reference_index] = best_value + cost[
                    fresh_index, reference_index
                ]
                parent[fresh_index, reference_index] = best_index
    current = int(np.argmin(dynamic[-1]))
    result = [current]
    for fresh_index in range(fresh_count - 1, 0, -1):
        current = int(parent[fresh_index, current])
        if current < 0:
            raise RuntimeError("failed to backtrack monotonic frame match")
        result.append(current)
    return list(reversed(result))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh-dir", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-cost", type=float)
    args = parser.parse_args()
    fresh = sorted(args.fresh_dir.resolve().glob("*.png"))
    reference = sorted(args.reference_dir.resolve().glob("*.png"))
    fresh_features = np.stack([embedding(path) for path in fresh])
    reference_features = np.stack([embedding(path) for path in reference])
    cost = np.mean(
        (fresh_features[:, None, :] - reference_features[None, :, :]) ** 2,
        axis=-1,
    )
    indices = monotonic_match(cost)
    selected_costs = np.asarray([cost[index, match] for index, match in enumerate(indices)])
    median = float(np.median(selected_costs))
    mad = float(np.median(np.abs(selected_costs - median)))
    threshold = median + 4.0 * max(mad, 1e-6)
    matches = []
    accepted = {}
    for index, reference_index in enumerate(indices):
        value = float(selected_costs[index])
        is_accepted = value <= threshold and (args.max_cost is None or value <= args.max_cost)
        item = {
            "fresh": fresh[index].name,
            "reference": reference[reference_index].name,
            "cost": value,
            "accepted": is_accepted,
        }
        matches.append(item)
        if is_accepted:
            accepted[fresh[index].name] = reference[reference_index].name
    report = {
        "schema_version": 1,
        "stage": "match_capture_frames_by_content",
        "fresh_count": len(fresh),
        "reference_count": len(reference),
        "accepted_count": len(accepted),
        "cost_p50": median,
        "cost_p95": float(np.quantile(selected_costs, 0.95)),
        "acceptance_threshold": threshold,
        "max_cost": args.max_cost,
        "accepted_mapping": accepted,
        "matches": matches,
    }
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
