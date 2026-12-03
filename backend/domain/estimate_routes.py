"""Expose measurement reference checks and real covariance ranking."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain.estimates import history,lookup,queue
from domain.hole_history import HoleExample,listing,record
router=APIRouter(tags=["Fit candidates"])


@router.post("/hole-references",status_code=201)
def train(body:HoleExample,_actor=Depends(allow("admin"))):
    with transaction() as conn:
        return record(conn,body)


@router.get("/hole-references")
def samples(_actor=Depends(allow())):
    with transaction() as conn:
        return listing(conn)


@router.post("/rails/{code}/estimates",status_code=202)
def infer(code:str,_actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return {"job":queue(conn,code)}


@router.get("/rails/{code}/estimates")
def snapshots(code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return history(conn,code)


@router.get("/rails/{code}/estimates/{ref}")
def snapshot(code:str,ref:int,_actor=Depends(allow())):
    with transaction() as conn:
        return lookup(conn,code,ref)
