from fastapi import APIRouter, HTTPException, status, Depends
from database import get_db
from sqlalchemy.orm import Session
import models
import schema
import OAuth2
from hashing import hash_password
from hashing import verify_password
from pydantic import BaseModel, Field

router = APIRouter(
    prefix="/users",
    tags=["users"]
)

class AccountUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=20)
    current_password: str | None = Field(default=None, min_length=8, max_length=18)
    new_password: str | None = Field(default=None, min_length=8, max_length=18)

@router.get("/me", response_model=schema.user_output)
def get_me(current_user=Depends(OAuth2.get_current_user)):
    return current_user

@router.put("/me", status_code=status.HTTP_200_OK, response_model=schema.user_output)
def update_me(request: AccountUpdate, db: Session = Depends(get_db), current_user=Depends(OAuth2.get_current_user)):
    if request.username is not None:
        existing = db.query(models.user).filter(models.user.username == request.username, models.user.id != current_user.id).first()
        if existing:
            raise HTTPException(status_code=409, detail="Username already exists")
        current_user.username = request.username
    if request.current_password or request.new_password:
        if not request.current_password or not request.new_password:
            raise HTTPException(status_code=422, detail="Enter both current and new password")
        if not verify_password(request.current_password, current_user.password):
            raise HTTPException(status_code=401, detail="Current password is incorrect")
        current_user.password = hash_password(request.new_password)
    if request.username is None and request.current_password is None and request.new_password is None:
        raise HTTPException(status_code=422, detail="Provide a username or password change")
    db.commit(); db.refresh(current_user)
    return current_user

@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(db: Session = Depends(get_db), current_user=Depends(OAuth2.get_current_user)):
    db.query(models.room_member).filter_by(user_id=current_user.id).delete()
    db.query(models.room).filter_by(admin_id=current_user.id).delete()
    db.delete(current_user); db.commit()

#------------------create the user----------------------------
@router.post("/create",status_code=status.HTTP_201_CREATED)
def create_user(request: schema.user, db: Session = Depends(get_db)):
    if db.query(models.user).filter(models.user.username == request.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    hashed_password = hash_password(request.password)
    user = models.user(username=request.username, password=hashed_password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return schema.user_output.model_validate(user)
#----------------get the user--------------------------------
@router.get("/get/{id}",status_code=status.HTTP_200_OK,response_model=schema.user_output)
def get_user(id: int, db: Session = Depends(get_db), current_user=Depends(OAuth2.get_current_user)):
    user = db.query(models.user).filter(models.user.id == id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user
#---------------delete the user------------------------
@router.delete("/delete/{id}",status_code=status.HTTP_204_NO_CONTENT)
def delete_user(id: int, db: Session = Depends(get_db), current_user=Depends(OAuth2.get_current_user)):
    user = db.query(models.user).filter(models.user.id == id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(user)
    db.commit()
    return None

#--------------update the user---------------
@router.put("/update/{id}",status_code=status.HTTP_202_ACCEPTED)
def update_user(id: int, request: schema.user, db: Session = Depends(get_db), current_user=Depends(OAuth2.get_current_user)):
    user = db.query(models.user).filter(models.user.id == id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.username = request.username
    user.password = hash_password(request.password)
    db.commit()
    db.refresh(user)
    return schema.user_output.model_validate(user)

