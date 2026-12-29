"""Stock and change metrics on frozen held-out supports."""

from collections import Counter, defaultdict
from datetime import date
from math import fsum, isclose, sqrt
from random import Random
from typing import Any, Literal

from pydantic import Field, model_validator
from shapely.geometry import shape

from .baseline import metric_crs
from .contracts import Contract, EstimateBundle, Identifier, Nonnegative, Versioned


class ReferencePair(Contract):
    reference_id: Identifier
    stand_uid: Identifier
    group: Identifier
    split: Literal["train", "validation", "test"]
    basis: Literal["paired_fields", "repeat_lidar", "operations_with_biomass", "synthetic"]
    independent: bool
    event_class: Literal["clear_cut", "thinning", "other_disturbance", "no_change", "unknown"]
    event_start: date | None = None
    event_end: date | None = None
    event_evidence: str | None = None
    t0: date
    t1: date
    geometry: dict[str, Any]
    c0_tc: Nonnegative
    c1_tc: Nonnegative

    @model_validator(mode="after")
    def validate_dates(self):
        if self.t0 >= self.t1:
            raise ValueError("reference dates are out of order")
        if self.event_class in {"clear_cut", "thinning", "other_disturbance"} and (
            self.event_start is None
            or self.event_end is None
            or not self.event_evidence
            or not self.t0 <= self.event_start <= self.event_end <= self.t1
        ):
            raise ValueError("reference event needs bounded dates and execution evidence")
        return self


class ReferenceSet(Versioned):
    crs: str
    synthetic: bool
    pool: Literal["living_aboveground"]
    pairs: list[ReferencePair] = Field(min_length=1)

    @model_validator(mode="after")
    def reject_leakage(self):
        ids = set()
        targets = set()
        splits = {}
        for pair in self.pairs:
            identity = (pair.stand_uid, pair.t0, pair.t1)
            if pair.reference_id in ids or identity in targets:
                raise ValueError("duplicate reference pair")
            ids.add(pair.reference_id)
            targets.add(identity)
            for key in (("group", pair.group), ("stand", pair.stand_uid)):
                if splits.setdefault(key, pair.split) != pair.split:
                    raise ValueError(f"reference {key[0]} crosses evaluation splits")
            if self.synthetic != (pair.basis == "synthetic"):
                raise ValueError("reference basis and synthetic flag disagree")
        return self


class AnnualStand(Contract, extra="ignore"):
    stand_uid: Identifier
    inventory_t0: date
    inventory_t1: date
    status: Literal["experimental", "no_estimate"]
    b0_delta_tC: float | None
    b2_delta_tC: float | None


class AnnualComparison(Versioned, extra="ignore"):
    model_id: Literal["B2-annual-stock-v1"]
    temporal_resolution: Literal["annual"]
    status: Literal["experimental", "blocked_no_comparable_stands"]
    inventory_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    synthetic: bool
    map_years: tuple[int, int]
    stands: list[AnnualStand]

    @model_validator(mode="after")
    def validate_scope(self):
        if not 1 <= self.map_years[0] < self.map_years[1] <= 9999:
            raise ValueError("annual comparison years must be strictly ordered")
        identities = set()
        comparable = False
        for row in self.stands:
            key = (row.stand_uid, row.inventory_t0, row.inventory_t1)
            if key in identities:
                raise ValueError("duplicate annual comparison stand interval")
            identities.add(key)
            if row.status == "experimental":
                comparable = True
                if (
                    (row.inventory_t0.year, row.inventory_t1.year) != self.map_years
                    or row.b0_delta_tC is None
                    or row.b2_delta_tC is None
                ):
                    raise ValueError("annual comparison row lacks matched years or stocks")
        if comparable != (self.status == "experimental"):
            raise ValueError("annual comparison status does not match its stand results")
        return self

    def summarize(self, pairs, baseline):
        rows = {
            (row.stand_uid, row.inventory_t0, row.inventory_t1): row
            for row in self.stands
            if row.status == "experimental"
        }
        baseline_rows = {(row.stand_uid, row.t0, row.t1): row for row in baseline.estimates}
        differences = []
        for pair in pairs:
            key = (pair.stand_uid, pair.t0, pair.t1)
            row = rows.get(key)
            if row is not None:
                inventory = baseline_rows[key]
                delta = inventory.c1_tc - inventory.c0_tc
                if not isclose(row.b0_delta_tC, delta, rel_tol=1e-12, abs_tol=1e-12):
                    raise ValueError("annual comparison B0 change does not match the inventory")
                differences.append(row.b2_delta_tC - delta)
        return {
            "model_id": self.model_id,
            "status": self.status,
            "temporal_resolution": self.temporal_resolution,
            "map_years": self.map_years,
            "common_pair_count": len(differences),
            "disagreement_with_b0_tC": error_metrics(differences),
        }


def eligible_pairs(pairs):
    included, excluded = [], Counter()
    for pair in pairs:
        if pair.split != "test":
            excluded["outside_test_split"] += 1
        elif not pair.independent:
            excluded["not_independent"] += 1
        elif pair.basis not in {"paired_fields", "repeat_lidar", "synthetic"}:
            excluded["ineligible_reference_basis"] += 1
        else:
            included.append(pair)
    return included, dict(excluded)


def error_metrics(errors):
    if not errors:
        return None
    return {
        "count": len(errors),
        "mae": fsum(abs(error) for error in errors) / len(errors),
        "rmse": sqrt(fsum(error**2 for error in errors) / len(errors)),
        "bias": fsum(errors) / len(errors),
    }


def paired_improvement(groups, seed=0):
    counts = [(fsum(group), len(group)) for _, group in sorted(groups.items())]
    result = {
        "independent_groups": len(counts),
        "mean_mae_improvement_tC": (
            fsum(total for total, _ in counts) / sum(count for _, count in counts)
            if counts
            else None
        ),
        "experimental_bootstrap_95pct_tC": None,
    }
    if len(counts) >= 2:
        rng = Random(seed)
        scores = []
        for _ in range(2000):
            sample = rng.choices(counts, k=len(counts))
            scores.append(fsum(total for total, _ in sample) / sum(count for _, count in sample))
        scores.sort()
        result["experimental_bootstrap_95pct_tC"] = [scores[49], scores[1949]]
    return result


def evaluate(
    reference: ReferenceSet | None,
    models: list[EstimateBundle],
    *,
    annual: AnnualComparison | None = None,
    approved_reference_ids: set[str] | None = None,
):
    if not models:
        raise ValueError("at least one estimate bundle is required")
    synthetic = reference.synthetic if reference is not None else models[0].synthetic
    crs = metric_crs(reference.crs if reference is not None else models[0].analysis_crs)
    if len({model.model_id for model in models}) != len(models):
        raise ValueError("model IDs must be unique for comparison")
    if annual is not None and annual.synthetic != synthetic:
        raise ValueError("annual and paired comparisons must have matching data class")
    reference_pairs = reference.pairs if reference is not None else []
    eligible, reference_exclusions = eligible_pairs(reference_pairs)
    if approved_reference_ids is not None:
        matched = [pair for pair in eligible if pair.reference_id in approved_reference_ids]
        if len(eligible) != len(matched):
            reference_exclusions["outside_reference_audit"] = len(eligible) - len(matched)
        eligible = matched
    scores: dict[str, dict] = {}
    omissions: dict[str, dict] = {}
    for model in models:
        if model.synthetic != synthetic or metric_crs(model.analysis_crs) != crs:
            raise ValueError("model and reference must have matching CRS and data class")
        rows = {(row.stand_uid, row.t0, row.t1): row for row in model.estimates}
        if len(rows) != len(model.estimates):
            raise ValueError("duplicate estimate for a stand and interval")
        scores[model.model_id] = matched = {}
        omissions[model.model_id] = excluded = Counter()
        for pair in eligible:
            if model.date_basis != "observation":
                excluded["non_observation_date_basis"] += 1
                continue
            row = rows.get((pair.stand_uid, pair.t0, pair.t1))
            if row is None or row.status == "no_estimate":
                excluded["missing_estimate"] += 1
                continue
            support = shape(pair.geometry)
            if (
                support.geom_type not in {"Polygon", "MultiPolygon"}
                or not support.is_valid
                or support.area <= 0
            ):
                raise ValueError(f"invalid reference support for {pair.reference_id}")
            if row.common_support is None or not support.equals(shape(row.common_support)):
                excluded["support_mismatch"] += 1
                continue
            if row.c0_tc is None or row.c1_tc is None:
                raise ValueError("estimate with a valid status is missing stock")
            before = row.c0_tc - pair.c0_tc
            after = row.c1_tc - pair.c1_tc
            matched[pair.reference_id] = (before, after, after - before, support.area / 10_000)

    common = set.intersection(*(set(values) for values in scores.values()))
    pairs = {pair.reference_id: pair for pair in eligible}
    report = {}
    for model_id, rows in scores.items():
        common_rows = [rows[key] for key in sorted(common)]
        by_event = defaultdict(list)
        for key in sorted(common):
            by_event[pairs[key].event_class].append(rows[key][2])
        report[model_id] = {
            "coverage": len(rows) / len(eligible) if eligible else None,
            "omissions": dict(omissions[model_id]),
            "C0_tC": error_metrics([row[0] for row in common_rows]),
            "C1_tC": error_metrics([row[1] for row in common_rows]),
            "delta_tC": error_metrics([row[2] for row in common_rows]),
            "delta_tC_ha": error_metrics([row[2] / row[3] for row in common_rows]),
            "delta_tC_by_event": {key: error_metrics(value) for key, value in by_event.items()},
        }
    comparisons = {}
    baseline = models[0].model_id
    for model in models[1:]:
        groups = defaultdict(list)
        for key in sorted(common):
            groups[pairs[key].group].append(
                abs(scores[baseline][key][2]) - abs(scores[model.model_id][key][2])
            )
        comparisons[model.model_id] = paired_improvement(groups)
    if reference is None:
        status = "blocked_reference_unavailable"
    elif not eligible:
        status = "blocked_no_eligible_pairs"
    else:
        status = "experimental" if common else "blocked_no_common_pairs"
    result = {
        "schema_version": 1,
        "status": status,
        "synthetic": synthetic,
        "reference_pair_count": len(reference_pairs),
        "reference_exclusions": reference_exclusions,
        "eligible_test_pair_count": len(eligible),
        "common_pair_count": len(common),
        "common_group_count": len({pairs[key].group for key in common}),
        "models": report,
        "comparison_baseline": baseline,
        "pairwise_against_baseline": comparisons,
    }
    if annual is not None:
        result["annual_comparison"] = annual.summarize(
            (pairs[key] for key in sorted(common)), models[0]
        )
    return result
