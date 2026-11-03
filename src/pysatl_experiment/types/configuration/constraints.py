"""Reusable scalar constraints for configuration values."""

from typing import Annotated

from pydantic import Field


PositiveInt = Annotated[int, Field(strict=True, gt=0)]
NonNegativeInt = Annotated[int, Field(strict=True, ge=0)]
FiniteNumber = Annotated[float, Field(strict=True, allow_inf_nan=False)]
NonEmptyString = Annotated[str, Field(strict=True, min_length=1, pattern=r".*\S.*")]
