from pydantic import BaseModel, ConfigDict, Field

from app.domain.vocabulary import Diet


class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Diet
    # Required: a missing list must never be read as "no allergies".
    allergens: list[str] = Field(max_length=20)
    city: str = Field(min_length=1, max_length=40)
    budget: int | None = Field(default=None, gt=0, le=1_000_000)


class EvalTokenResponse(BaseModel):
    token: str
