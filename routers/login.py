from fastapi import APIRouter , Depends , HTTPException , status
from database import get_db
from sqlalchemy.orm import Session
import schema
from datetime import timedelta
import models
from fastapi.security import OAuth2PasswordRequestForm
from auth_token import create_access_token , ACCESS_TOKEN_EXPIRE_MINUTES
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
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return schema.Token(access_token=access_token, token_type="bearer")



