"""宝宝档案：查看 / 更新（首次保存即创建）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..ageutil import baby_now_text
from ..database import get_db
from ..models import Baby
from ..schemas import BabyIn
from ..security import get_current_user

router = APIRouter(prefix="/api/baby", tags=["baby"])


def baby_dict(baby: Baby | None) -> dict | None:
    if baby is None:
        return None
    return {
        "id": baby.id,
        "name": baby.name,
        "gender": baby.gender,
        "birth_date": baby.birth_date.isoformat() if baby.birth_date else None,
        "birth_height_cm": baby.birth_height_cm,
        "birth_weight_kg": baby.birth_weight_kg,
        "age_now": baby_now_text(baby.birth_date),
    }


@router.get("")
def get_baby(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    baby = db.query(Baby).order_by(Baby.id).first()
    return {"baby": baby_dict(baby)}


@router.put("")
def save_baby(data: BabyIn, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    baby = db.query(Baby).order_by(Baby.id).first()
    if baby is None:
        baby = Baby()
        db.add(baby)
    baby.name = data.name.strip() or "宝宝"
    baby.gender = data.gender
    baby.birth_date = data.birth_date
    baby.birth_height_cm = data.birth_height_cm
    baby.birth_weight_kg = data.birth_weight_kg
    db.commit()
    return {"baby": baby_dict(baby)}
