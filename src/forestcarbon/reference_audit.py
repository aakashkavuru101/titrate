"""Freeze benchmark pairs from a local, externally supplied review."""

import hashlib
from collections import Counter
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from shapely.geometry import shape
from shapely.strtree import STRtree

from .baseline import metric_crs
from .contracts import Contract, Identifier, Source, Versioned
from .evaluation import ReferenceSet, eligible_pairs
from .pipeline import load_document, write_json

Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Evidence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Task = Literal["stock_change", "harvest_loss"]
Count = Annotated[int, Field(ge=0)]
HARVEST = {"clear_cut", "thinning"}


class PairEvidence(Contract):
    spatial_support: Evidence
    measurement_dates: Evidence
    biomass_conversion: Evidence
    independence: Evidence
    reuse_rights: Evidence
    event: Evidence | None = None


class PairReview(Contract):
    reference_id: Identifier
    decision: Literal["accepted", "pending", "rejected"]
    evidence: PairEvidence | None = None

    @model_validator(mode="after")
    def require_accepted_evidence(self):
        if self.decision == "accepted" and self.evidence is None:
            raise ValueError(f"accepted reference {self.reference_id} requires documented evidence")
        return self


class Review(Versioned):
    task: Task
    reference_sha256: Digest
    reviewer: Evidence
    decisions: list[PairReview]

    @model_validator(mode="after")
    def unique_decisions(self):
        if len({row.reference_id for row in self.decisions}) != len(self.decisions):
            raise ValueError("duplicate reference review decision")
        return self


class ReferenceAudit(Versioned):
    task: Task
    reference_sha256: Digest
    review_sha256: Digest
    status: Literal["ready_for_benchmark", "blocked_no_accepted_pairs", "blocked_no_harvest_pairs"]
    synthetic: bool
    accepted_reference_ids: list[Identifier]
    accepted_groups: Count
    event_counts: dict[str, Count]
    exclusions: dict[str, Count]

    @model_validator(mode="after")
    def validate_status(self):
        if len(set(self.accepted_reference_ids)) != len(self.accepted_reference_ids):
            raise ValueError("duplicate frozen reference ID")
        if self.status == "ready_for_benchmark" and not self.accepted_reference_ids:
            raise ValueError("ready audit requires frozen reference IDs")
        if (
            self.status == "ready_for_benchmark"
            and self.task == "harvest_loss"
            and not any(self.event_counts.get(event) for event in HARVEST)
        ):
            raise ValueError("harvest benchmark requires an accepted harvest")
        return self

    def selection(self, reference, reference_sha256):
        if self.reference_sha256 != reference_sha256 or self.synthetic != reference.synthetic:
            raise ValueError(
                "reference audit does not match the exact reference file and data class"
            )
        if self.status != "ready_for_benchmark":
            return set()
        selected = set(self.accepted_reference_ids)
        eligible, _ = eligible_pairs(reference.pairs)
        rows = [pair for pair in eligible if pair.reference_id in selected]
        if len(rows) != len(selected):
            raise ValueError("reference audit selects an ineligible or unknown pair")
        if self.task == "harvest_loss" and (
            not any(pair.event_class in HARVEST for pair in rows)
            or any(pair.event_class not in HARVEST | {"no_change"} for pair in rows)
        ):
            raise ValueError("reference audit selects incompatible harvest event classes")
        return selected


def load_pinned_reference(path, source_path):
    source = Source.model_validate(load_document(source_path))
    if source.rights not in {"approved", "synthetic"} or "benchmark" not in source.allowed_uses:
        raise ValueError("reference is not approved for benchmark use")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != source.sha256:
        raise ValueError("reference checksum mismatch")
    reference = ReferenceSet.model_validate_json(payload)
    if reference.synthetic != (source.rights == "synthetic"):
        raise ValueError("reference manifest and data classification do not agree")
    return reference, source.sha256


def validate_split_geometry(reference):
    metric_crs(reference.crs)
    geometries = [shape(pair.geometry) for pair in reference.pairs]
    for pair, geometry in zip(reference.pairs, geometries, strict=True):
        if (
            geometry.geom_type not in {"Polygon", "MultiPolygon"}
            or not geometry.is_valid
            or geometry.area <= 0
        ):
            raise ValueError(f"invalid reference polygon for {pair.reference_id}")
    if len({pair.split for pair in reference.pairs}) < 2:
        return
    index = STRtree(geometries)
    for i, geometry in enumerate(geometries):
        split = reference.pairs[i].split
        if any(
            j > i
            and reference.pairs[j].split != split
            and geometry.intersection(geometries[j]).area > 0
            for j in index.query(geometry)
        ):
            raise ValueError("reference polygons overlap across evaluation splits")


def audit_references(reference_path, source_path, review_path, output):
    reference, reference_hash = load_pinned_reference(reference_path, source_path)
    review_bytes = review_path.read_bytes()
    review = Review.model_validate_json(review_bytes)
    if review.reference_sha256 != reference_hash:
        raise ValueError("review does not match the exact reference file")
    validate_split_geometry(reference)
    decisions = {row.reference_id: row for row in review.decisions}
    if decisions.keys() - {pair.reference_id for pair in reference.pairs}:
        raise ValueError("review names a reference ID outside the candidate file")

    eligible, exclusions = eligible_pairs(reference.pairs)
    excluded = Counter(exclusions)
    accepted = []
    for pair in eligible:
        decision = decisions.get(pair.reference_id)
        if decision is None:
            excluded["unreviewed"] += 1
        elif decision.decision != "accepted":
            excluded[decision.decision] += 1
        elif review.task == "harvest_loss" and pair.event_class not in HARVEST | {"no_change"}:
            excluded["ineligible_harvest_event_class"] += 1
        else:
            if review.task == "harvest_loss" and not decision.evidence.event:
                raise ValueError(
                    f"accepted harvest benchmark pair {pair.reference_id} needs event evidence"
                )
            accepted.append(pair)

    event_counts = Counter(pair.event_class for pair in accepted)
    if not accepted:
        status = "blocked_no_accepted_pairs"
    elif review.task == "harvest_loss" and not any(event_counts[event] for event in HARVEST):
        status = "blocked_no_harvest_pairs"
    else:
        status = "ready_for_benchmark"
    result = ReferenceAudit(
        schema_version=1,
        task=review.task,
        reference_sha256=reference_hash,
        review_sha256=hashlib.sha256(review_bytes).hexdigest(),
        status=status,
        synthetic=reference.synthetic,
        accepted_reference_ids=sorted(pair.reference_id for pair in accepted),
        accepted_groups=len({pair.group for pair in accepted}),
        event_counts=event_counts,
        exclusions=excluded,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, result.model_dump(mode="json"))
    return 0 if status == "ready_for_benchmark" else 2
