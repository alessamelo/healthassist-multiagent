"""
Laboratory result schemas.

Mirrors one row of the laboratory table in
01_Frontend/components/laboratory_form.py:

    {"test": str, "value": float, "unit": str, "date": str | None,
     "reference_interval": {"lower": float | None, "upper": float | None} | None}

Each result carries its own unit; no unit is assumed to be shared across
results. Reference intervals are optional because laboratories report them
differently (and some tests have only one bound).
"""

from __future__ import annotations

import math
import datetime as dt
from typing import Annotated, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Numeric values must be real numbers (int or float). Strict mode rejects
# strings and booleans instead of silently coercing them.
StrictNumber = Annotated[float, Field(strict=True)]

TEST_NAME_MAX = 120
UNIT_MAX = 40


def _require_finite(value: Optional[float]) -> Optional[float]:
    if value is not None and not math.isfinite(value):
        raise ValueError("must be a finite number (NaN and infinity are not allowed)")
    return value


class ReferenceInterval(BaseModel):
    """Reference interval reported for a laboratory result."""

    model_config = ConfigDict(extra="forbid")

    lower: Optional[StrictNumber] = Field(
        default=None, description="Lower bound of the reference interval.")
    upper: Optional[StrictNumber] = Field(
        default=None, description="Upper bound of the reference interval.")

    _finite = field_validator("lower", "upper")(_require_finite)

    @model_validator(mode="after")
    def _check_bounds(self) -> "ReferenceInterval":
        if self.lower is None and self.upper is None:
            raise ValueError("a reference interval needs at least one bound (lower or upper)")
        if self.lower is not None and self.upper is not None and self.lower > self.upper:
            raise ValueError("the lower bound cannot be greater than the upper bound")
        return self


class LaboratoryResult(BaseModel):
    """A single laboratory measurement as submitted by the frontend."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    test: str = Field(min_length=1, max_length=TEST_NAME_MAX,
                      description="Laboratory test name, e.g. 'Creatinine'.")
    value: StrictNumber = Field(description="Numeric result of the measurement.")
    unit: str = Field(min_length=1, max_length=UNIT_MAX,
                      description="Measurement unit of this result, e.g. 'mg/dL'.")
    date: Optional[dt.date] = Field(
        default=None, description="Sample or report date (ISO format YYYY-MM-DD).")
    reference_interval: Optional[ReferenceInterval] = Field(
        default=None, description="Reference interval reported with the result.")

    _finite = field_validator("value")(_require_finite)

    @field_validator("date", mode="before")
    @classmethod
    def _empty_date_is_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("date")
    @classmethod
    def _not_in_future(cls, value: Optional[dt.date]) -> Optional[dt.date]:
        if value is not None and value > dt.date.today():
            raise ValueError("the date cannot be in the future")
        return value


LaboratoryResults = List[LaboratoryResult]
