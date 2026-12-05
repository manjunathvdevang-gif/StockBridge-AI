from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..core.security import create_access_token, get_current_user, verify_password
from ..database import get_db
from ..models import Customer, User
from ..schemas.auth import LoginRequest, TokenResponse, UserProfile

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _to_profile(db: Session, user: User) -> UserProfile:
    customer_code = None
    if user.customer_id:
        cust = db.query(Customer).filter(Customer.id == user.customer_id).first()
        if cust:
            customer_code = cust.customer_code
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        shop_id=user.shop_id,
        customer_id=user.customer_id,
        customer_code=customer_code,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(user)
    return TokenResponse(access_token=token, user=_to_profile(db, user))


@router.get("/me", response_model=UserProfile)
def me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _to_profile(db, current_user)
