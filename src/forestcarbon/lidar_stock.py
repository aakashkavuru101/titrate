"""Candidate above-ground carbon density from mean LiDAR canopy height."""

from dataclasses import dataclass
from typing import Literal

from pydantic import Field

from .baseline import density
from .contracts import Component, Contract, StandPart, Versioned


class SlopeCheck(Contract):
    study: str = Field(min_length=1)
    slope_m3_ha_per_m: float = Field(gt=0)
    intercept_m3_ha: float
    plots: int = Field(gt=0)


class HeightEquation(Versioned):
    equation_id: str = Field(min_length=1)
    status: Literal["candidate"]
    species: list[str] = Field(min_length=1)
    statistic: Literal["first_return_mean_with_ground"]
    slope_m3_ha_per_m: float = Field(gt=0)
    fit_rmse_m3_ha: float = Field(gt=0)
    plots: int = Field(gt=0)
    max_mean_height_m: float = Field(gt=0)
    citation: str = Field(min_length=1)
    slope_checks: list[SlopeCheck] = Field(min_length=1)
    slope_checks_citation: str = Field(min_length=1)


@dataclass(frozen=True)
class HeightStock:
    volume_m3_ha: float
    carbon_tc_ha: float
    fit_rmse_tc_ha: float
    other_studies_tc_ha: tuple[float, float]


def stock(mean_height_m, statistic, species, age_years, equation, factors):
    """Convert one stand's mean canopy height with the project's above-ground factors."""
    if statistic != equation.statistic:
        raise ValueError(f"{equation.equation_id} needs {equation.statistic}, not {statistic}")
    if species not in equation.species:
        raise ValueError(f"{equation.equation_id} does not cover {species}")
    if not 0 <= mean_height_m <= equation.max_mean_height_m:
        raise ValueError("mean canopy height is outside the range of the field plots")

    # Carbon is proportional to volume, so one unit conversion serves every term.
    component = Component(species=species, age_years=age_years, volume=1, basis="m3_per_ha")
    part = StandPart(source_row_id="unit", stand_uid="unit", geometry={}, components=[component])
    carbon_per_m3, reasons = density(part, 1, factors)
    if carbon_per_m3 is None:
        raise ValueError(f"no above-ground factor: {', '.join(reasons)}")

    volume = equation.slope_m3_ha_per_m * mean_height_m
    others = [
        max(0.0, check.slope_m3_ha_per_m * mean_height_m + check.intercept_m3_ha) * carbon_per_m3
        for check in equation.slope_checks
    ]
    return HeightStock(
        volume_m3_ha=volume,
        carbon_tc_ha=volume * carbon_per_m3,
        fit_rmse_tc_ha=equation.fit_rmse_m3_ha * carbon_per_m3,
        other_studies_tc_ha=(min(others), max(others)),
    )
