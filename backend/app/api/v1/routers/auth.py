from fastapi import APIRouter, Depends, HTTPException
from app.api.deps.auth import get_current_user, get_auth_provider, ClerkAuthProvider
from app.schemas.auth import AuthContext

router = APIRouter()

@router.get("/me", response_model=AuthContext)
async def get_me(current_user: AuthContext = Depends(get_current_user)):
    """
    Returns the authenticated user's context, including roles and project memberships.
    """
    return current_user


@router.post("/register")
async def register_user(current_user: AuthContext = Depends(get_current_user)):
    """Existing mappings only until an explicit enrollment flow is available."""
    if not isinstance(get_auth_provider(), ClerkAuthProvider):
        raise HTTPException(status_code=400, detail="Registration is only supported for Clerk currently")
    return {"message": "User already mapped"}
