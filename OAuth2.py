from fastapi import Depends , HTTPException , status
from fastapi.security import OAuth2PasswordRequestForm , OAuth2PasswordBearer
from database import get_db
import auth_token
from sqlalchemy.orm import Session
#-------------------define the OAuth2-----------------
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")
#------------------get current user-------------------
async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    return auth_token.verify_token(token, credentials_exception,db)
