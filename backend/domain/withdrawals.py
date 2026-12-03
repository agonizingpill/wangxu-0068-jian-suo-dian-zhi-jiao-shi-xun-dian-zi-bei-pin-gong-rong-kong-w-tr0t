"""Withdraw a numbered batch of approved hole samples and retire its snapshots."""
from psycopg.types.json import Jsonb
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain.assets import Ref
from domain.recalc import SAMPLE_LOCK,schedule

REASON_WITHDRAWN="training_samples_withdrawn"
REASON_UNTRACEABLE="unverifiable_sample_provenance"


class WithdrawalInput(BaseModel):
    code:Ref|None=None
    batch_code:Ref|None=None
    sample_codes:list[Ref]=Field(default_factory=list,max_length=500)
    reason:str|None=Field(default=None,max_length=200)

    def targets(self):
        if not self.batch_code and not self.sample_codes:
            raise DomainError(422,"A batch number or sample list is required")
        return self.batch_code,self.sample_codes


def withdrawal(conn,code):
    row=conn.execute("SELECT * FROM sample_withdrawals WHERE code=%s",(code,)).fetchone()
    if not row:
        raise DomainError(404,"Sample withdrawal not found")
    return row


def listing(conn,limit=50):
    return conn.execute("SELECT * FROM sample_withdrawals ORDER BY withdrawn_at DESC LIMIT %s",(limit,)).fetchall()


def _existing_for_batch(conn,batch_code):
    return conn.execute("SELECT * FROM sample_withdrawals WHERE batch_code=%s",(batch_code,)).fetchone()


def withdraw(conn,body,actor):
    batch_code,sample_codes=body.targets()
    # Same serialisation point as estimate calculation: whichever transaction
    # wins decides whether the batch is inside the resulting snapshot.
    conn.execute("SELECT pg_advisory_xact_lock(%s)",(SAMPLE_LOCK,))
    if body.code:
        previous=conn.execute("SELECT * FROM sample_withdrawals WHERE code=%s",(body.code,)).fetchone()
        if previous:
            return {"withdrawal":previous,"replayed":True,**_summary(conn,previous)}
    if batch_code:
        previous=_existing_for_batch(conn,batch_code)
        if previous:
            # Retries are idempotent: the same tainted snapshots and rails are
            # recomputed without creating a second job for an unchanged set.
            return {"withdrawal":previous,"replayed":True,**_summary(conn,previous)}
        rows=conn.execute("SELECT code FROM accepted_hole_examples WHERE batch_code=%s AND withdrawn_at IS NULL "
                          "ORDER BY code FOR UPDATE",(batch_code,)).fetchall()
    else:
        rows=conn.execute("SELECT code FROM accepted_hole_examples WHERE code=ANY(%s::text[]) AND withdrawn_at IS NULL "
                          "ORDER BY code FOR UPDATE",(sample_codes,)).fetchall()
    codes=[row["code"] for row in rows]
    if not codes and sample_codes:
        previous=conn.execute("SELECT * FROM sample_withdrawals WHERE sample_codes ?& %s::text[] "
                              "ORDER BY withdrawn_at LIMIT 1",(sample_codes,)).fetchone()
        if previous:
            return {"withdrawal":previous,"replayed":True,**_summary(conn,previous)}
    if not codes and batch_code:
        raise DomainError(404,"No approved hole samples belong to this batch")
    if not codes:
        raise DomainError(404,"No approved hole samples match this withdrawal")

    record=conn.execute("INSERT INTO sample_withdrawals(code,batch_code,sample_codes,withdrawn_by,reason) "
                        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
                        (body.code or f"WD-{batch_code or codes[0]}",batch_code,Jsonb(codes),actor,body.reason)).fetchone()
    conn.execute("UPDATE accepted_hole_examples SET withdrawn_at=now(),withdrawal_code=%s WHERE code=ANY(%s::text[])",
                 (record["code"],codes))
    return {"withdrawal":record,"replayed":False,**_summary(conn,record)}


def _summary(conn,record):
    """Disable every active snapshot that is tainted, then re-rank its rail."""
    codes=record["sample_codes"]
    tainted=conn.execute("SELECT id,rail_code FROM rail_estimates WHERE status='active' AND (sample_codes IS NULL "
                         "OR sample_codes ?| %s::text[]) ORDER BY rail_code,id FOR UPDATE",(codes,)).fetchall()
    if tainted:
        conn.execute("UPDATE rail_estimates SET status='disabled',disabled_at=now(),disabled_reason="
                     "CASE WHEN sample_codes IS NULL THEN %s ELSE %s END WHERE id=ANY(%s::bigint[])",
                     (REASON_UNTRACEABLE,REASON_WITHDRAWN,[row["id"] for row in tainted]))
    rails=sorted({row["rail_code"] for row in tainted})
    recalculations=[schedule(conn,rail_code) for rail_code in rails]
    return {"samples_withdrawn":codes,"estimates_disabled":[row["id"] for row in tainted],
            "recalculations":recalculations}
