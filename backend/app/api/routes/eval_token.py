from fastapi import APIRouter, Depends, Response

from app.api.deps import SessionDep, limit_eval
from app.schemas.eval_token import EvalTokenRequest, EvalTokenResponse
from app.services import eval_token

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", dependencies=[Depends(limit_eval)])
async def create_token(
    body: EvalTokenRequest, session: SessionDep, response: Response
) -> EvalTokenResponse:
    token = await eval_token.create_eval_user(
        session, body.diet, body.allergens, body.city, body.budget
    )
    response.headers["Cache-Control"] = "no-store"
    return EvalTokenResponse(token=token)
