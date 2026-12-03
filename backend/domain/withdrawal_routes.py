"""Retire batches of approved hole samples and every snapshot they taint."""
from fastapi import APIRouter,Depends,Query
from core.access import allow
from core.db import transaction
from domain.withdrawals import WithdrawalInput,listing,withdraw,withdrawal
router=APIRouter(tags=["Sample withdrawal"])


@router.post("/sample-withdrawals",status_code=201)
def retire(body:WithdrawalInput,actor=Depends(allow("admin"))):
    with transaction() as conn:
        return withdraw(conn,body,actor["username"])


@router.get("/sample-withdrawals")
def history(limit:int=Query(50,ge=1,le=200),_actor=Depends(allow())):
    with transaction() as conn:
        return listing(conn,limit)


@router.get("/sample-withdrawals/{code}")
def entry(code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return withdrawal(conn,code)
