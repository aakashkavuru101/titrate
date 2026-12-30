from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[\w.-]+$")]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
DateBasis = Literal["observation", "planning_snapshot"]
VolumeBasis = Literal["m3_total", "m3_per_ha"]
ReviewStatus = Literal["approved", "source_assumption"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, populate_by_name=True)


class Versioned(Contract):
    schema_version: Literal[1]


class Source(Contract):
    asset_id: Identifier
    provider: str = Field(min_length=1)
    version: str = Field(min_length=1)
    filename: Identifier
    url: str | None = None
    source_page: str | None = None
    retrieved_at: date | None = None
    acquisition_start: date | None = None
    acquisition_end: date | None = None
    snapshot_date: date | None = None
    published_at: date | None = None
    native_crs: str | None = None
    native_resolution_m: Nonnegative | None = None
    footprint_reference: str | None = None
    lineage: str = Field(min_length=1)
    attribution: str = Field(min_length=1)
    license_id: str = Field(min_length=1)
    rights: Literal["synthetic", "approved", "unverified", "blocked"]
    allowed_uses: set[
        Literal["baseline", "benchmark", "training", "redistribution", "document_review"]
    ] = Field(default_factory=set)
    rights_evidence: str | None = None
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def verify_metadata(self):
        if self.filename in {".", ".."}:
            raise ValueError("filename must name one file")
        if self.url:
            url = urlsplit(self.url)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("source URL must be HTTPS without embedded credentials")
        if self.rights == "approved" and not self.rights_evidence:
            raise ValueError("approved assets require a rights evidence reference")
        if (self.acquisition_start is None) != (self.acquisition_end is None):
            raise ValueError("acquisition dates must be supplied together")
        if self.acquisition_start and self.acquisition_end < self.acquisition_start:
            raise ValueError("acquisition dates are out of order")
        return self


class Manifest(Versioned):
    assets: list[Source]

    @model_validator(mode="after")
    def unique_asset_ids(self):
        if len({asset.asset_id for asset in self.assets}) != len(self.assets):
            raise ValueError("duplicate source asset ID")
        return self


class RunConfig(Versioned):
    source_manifest: str
    before_asset: Identifier
    after_asset: Identifier
    factors_asset: Identifier
    analysis_crs: str
    synthetic: bool
    min_coverage: Fraction = 0
    workspace: str
    review_status: ReviewStatus | None = None

    @model_validator(mode="after")
    def distinct_inputs(self):
        if len({self.before_asset, self.after_asset, self.factors_asset}) != 3:
            raise ValueError("before, after and factors must have distinct asset IDs")
        return self


class Component(Contract):
    species: str = Field(min_length=1)
    age_years: int | None = Field(ge=0)
    volume: Nonnegative | None
    basis: VolumeBasis


class StandPart(Contract):
    source_row_id: Identifier
    stand_uid: Identifier
    geometry: dict[str, Any]
    components: list[Component]


class Snapshot(Versioned):
    observed_at: date
    date_basis: DateBasis = "observation"
    crs: str
    parts: list[StandPart]

    @model_validator(mode="after")
    def unique_rows(self):
        if len({part.source_row_id for part in self.parts}) != len(self.parts):
            raise ValueError("duplicate snapshot source row ID")
        return self


class Factor(Contract):
    species: str
    min_age_years: int = Field(ge=0)
    max_age_years: int | None = Field(ge=0)
    wood_density_mg_m3: float = Field(gt=0)
    biomass_expansion: float = Field(ge=1)
    carbon_fraction: float = Field(gt=0, le=1)
    citation: str = Field(min_length=1)

    @model_validator(mode="after")
    def age_range(self):
        if self.max_age_years is not None and self.max_age_years < self.min_age_years:
            raise ValueError("factor age range is out of order")
        return self


class Factors(Versioned):
    version: str = Field(min_length=1)
    synthetic: bool
    factors: list[Factor] = Field(min_length=1)

    @model_validator(mode="after")
    def nonoverlapping_age_ranges(self):
        last_age: dict[str, int | None] = {}
        for row in sorted(self.factors, key=lambda item: (item.species, item.min_age_years)):
            previous_max = last_age.get(row.species, -1)
            if previous_max is None or row.min_age_years <= previous_max:
                raise ValueError(f"overlapping factor age ranges for {row.species}")
            last_age[row.species] = row.max_age_years
        return self


class Estimate(Contract):
    stand_uid: Identifier
    t0: date
    t1: date
    geometry: dict[str, Any]
    common_support: dict[str, Any] | None
    before_rows: list[Identifier]
    after_rows: list[Identifier]
    same_valid_area_ha: Nonnegative
    coverage: Fraction
    c0_tc: Nonnegative | None = Field(alias="C0_tC")
    c1_tc: Nonnegative | None = Field(alias="C1_tC")
    delta_tc: float | None = Field(alias="delta_tC")
    delta_co2_mass_t: float | None
    uncertainty_interval: None = None
    event_class: Literal["unknown"] = "unknown"
    event_confidence: None = None
    status: Literal["experimental", "no_estimate"]
    reasons: list[str]


class PreparedRun(Versioned):
    run_id: str
    before: Snapshot
    after: Snapshot
    factors: Factors


BASELINE_MODEL_ID = "B0-inventory-v1"
DISTURBANCE_MODEL_ID = "B1-optical-v1"


class DisturbanceParameters(Contract):
    inventory_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    remaining_fraction: Fraction
    planning_dates_allowed: bool = False
    code_commit: str | None = Field(default=None, pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class EstimateBundle(Versioned):
    run_id: str
    model_id: Identifier = BASELINE_MODEL_ID
    engine_version: str
    engine_sha256: str
    synthetic: bool
    analysis_crs: str
    factors_version: str
    date_basis: DateBasis = "observation"
    review_status: ReviewStatus | None = None
    min_coverage: Fraction
    sources: list[Source]
    estimates: list[Estimate]
    b1_parameters: DisturbanceParameters | None = None

    @model_validator(mode="after")
    def require_disturbance_parameters(self):
        if (self.model_id == DISTURBANCE_MODEL_ID) != (self.b1_parameters is not None):
            raise ValueError("disturbance model and B1 parameters must be supplied together")
        return self
