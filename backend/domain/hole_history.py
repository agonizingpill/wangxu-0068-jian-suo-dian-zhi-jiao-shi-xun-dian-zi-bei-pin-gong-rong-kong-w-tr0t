"""Curate approved residuals from actual bench fits."""
from hashlib import sha256
import json
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain.assets import Ref

FIELDS=("code","pitch_error","offset_error","depth_error","batch_code")


class HoleExample(BaseModel):
    code:Ref
    pitch_error:float=Field(ge=-3,le=3)
    offset_error:float=Field(ge=-3,le=3)
    depth_error:float=Field(ge=-5,le=5)
    batch_code:Ref|None=None


def listing(conn):
    return conn.execute("SELECT code,pitch_error,offset_error,depth_error,batch_code,withdrawn_at,withdrawal_code "
                        "FROM accepted_hole_examples ORDER BY code").fetchall()


def record(conn,body):
    values=(body.code,body.pitch_error,body.offset_error,body.depth_error,body.batch_code)
    existing=conn.execute("SELECT * FROM accepted_hole_examples WHERE code=%s FOR UPDATE",(body.code,)).fetchone()
    if existing is not None:
        if existing["withdrawn_at"] is not None:
            raise DomainError(409,"A withdrawn sample cannot be re-approved under the same code")
        if any(existing[key]!=value for key,value in zip(FIELDS,values)):
            raise DomainError(409,"An approved sample with this code already exists with different residuals")
        row=existing
    else:
        row=conn.execute("INSERT INTO accepted_hole_examples(code,pitch_error,offset_error,depth_error,batch_code) "
                         "VALUES (%s,%s,%s,%s,%s) RETURNING *",values).fetchone()
    # Re-recording can lift a rail out of waiting for enough clean examples;
    # identical data is deduplicated by fingerprint so retries enqueue nothing.
    from domain.recalc import resume_waiting
    row["retried_rails"]=resume_waiting(conn)
    return row


def summarize(rows):
    return sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()


def clean_set(conn):
    """Return only samples that have not been withdrawn, in deterministic order."""
    rows=conn.execute("SELECT code,pitch_error,offset_error,depth_error FROM accepted_hole_examples "
                      "WHERE withdrawn_at IS NULL ORDER BY code").fetchall()
    return rows,summarize(rows)
