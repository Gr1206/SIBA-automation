from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class SubmissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["entrada", "saida"]
    # Data de saída real, confirmada pelo utilizador. Só existe na saída.
    check_out: date | None = None

    @model_validator(mode="after")
    def check_out_matches_kind(self):
        if self.kind == "saida" and self.check_out is None:
            raise ValueError("Indique a data de saída real.")
        if self.kind == "entrada" and self.check_out is not None:
            raise ValueError("A entrada é comunicada sem data de saída.")
        return self


class SubmissionResolutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["accepted", "not_received"]
