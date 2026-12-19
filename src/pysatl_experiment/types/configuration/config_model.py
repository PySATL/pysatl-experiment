"""Shared settings for validated configuration objects."""

from pydantic import BaseModel, ConfigDict


class ConfigModel(BaseModel):
    """Reject unknown fields and non-finite numbers; validate default values."""

    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True, allow_inf_nan=False)
