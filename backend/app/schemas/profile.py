from pydantic import BaseModel, ConfigDict, Field

from app.domain.vocabulary import Diet


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    diet: Diet
    allergens: list[str] = Field(max_length=20)
    city: str = Field(min_length=1, max_length=40)
    address: str = Field(min_length=5, max_length=300)
    default_budget: int | None = Field(default=None, gt=0, le=1_000_000)


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    diet: Diet
    allergens: list[str]
    city: str
    address: str
    default_budget: int | None
