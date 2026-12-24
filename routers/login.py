from fastapi import APIRouter , Depends , HTTPException , status
from database import get_db
from sqlalchemy.orm import Session
import schema
from datetime import timedelta
import models
from fastapi.security import OAuth2PasswordRequestForm
from auth_token import create_access_token, create_refresh_token, ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY, ALGORITHM
from jose import jwt, JWTError
from hashing import verify_password

router = APIRouter(
    tags=["login"]
)

@router.post("/login",status_code=status.HTTP_200_OK)
def login(request: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.user).filter(models.user.username == request.username).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="username or password incorrect")
    if not verify_password(request.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="username or password incorrect"
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username, "uid": user.id}, expires_delta=access_token_expires
    )
    return schema.Token(access_token=access_token, token_type="bearer", refresh_token=create_refresh_token(user.username, user.id))

@router.post("/refresh", response_model=schema.Token)
def refresh(request: schema.RefreshRequest, db: Session = Depends(get_db)):
    invalid = HTTPException(status_code=401, detail="Session expired. Please log in again.")
    try:
        payload = jwt.decode(request.refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "refresh" or not payload.get("sub"):
            raise invalid
    except JWTError:
        raise invalid
    user = db.query(models.user).filter_by(id=payload.get("uid")).first()
    if not user:
        raise invalid
    return schema.Token(access_token=create_access_token({"sub": user.username, "uid": user.id}), token_type="bearer", refresh_token=request.refresh_token)



