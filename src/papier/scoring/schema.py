from pydantic import BaseModel, Field, field_validator


class ChunkScoreLLM(BaseModel):
    sentiment: float = Field(ge=-1.0, le=1.0)
    materiality: float = Field(ge=0.0, le=1.0)
    geo_risk: float = Field(ge=0.0, le=1.0)
    contract_award: int = Field(ge=0, le=1)
    guidance: int = Field(ge=0, le=1)
    mna: int = Field(ge=0, le=1)
    regulatory_export: int = Field(ge=0, le=1)
    litigation: int = Field(ge=0, le=1)
    analyst_action: int = Field(ge=0, le=1)
    commodity_move: int = Field(ge=0, le=1)

    @field_validator("contract_award", "guidance", "mna", "regulatory_export",
                     "litigation", "analyst_action", "commodity_move", mode="before")
    @classmethod
    def _coerce_flag(cls, v):
        if isinstance(v, bool):
            return 1 if v else 0
        if isinstance(v, (int, float)):
            return 1 if v >= 0.5 else 0
        if isinstance(v, str):
            s = v.strip().lower()
            if s in ("1", "true", "yes", "y"):
                return 1
            if s in ("0", "false", "no", "n", ""):
                return 0
        return 0
