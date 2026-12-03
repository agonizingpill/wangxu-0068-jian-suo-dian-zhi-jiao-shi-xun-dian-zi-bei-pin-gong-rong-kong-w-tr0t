"""Persist a signed-off cohort ranking snapshot for one rail lot."""
from psycopg.types.json import Jsonb
from core.errors import DomainError
from core.jobs import enqueue
from domain.assets import rail
from domain.hole_history import clean_set
from domain.metric import rank
from domain.recalc import SAMPLE_LOCK

MIN_SAMPLES=15


def queue(conn,code):
    rail(conn,code)
    return enqueue(conn,"rank_spares",{"code":code})


def history(conn,code):
    rail(conn,code)
    return conn.execute("SELECT id,rail_code,status,training_digest,sample_codes,disabled_at,disabled_reason "
                        "FROM rail_estimates WHERE rail_code=%s ORDER BY id",(code,)).fetchall()


def lookup(conn,code,ref):
    row=conn.execute("SELECT * FROM rail_estimates WHERE rail_code=%s AND id=%s",(code,ref)).fetchone()
    if not row:
        raise DomainError(404,"No compatibility snapshot for this rail")
    return row


def calculate(conn,code,*,job_id=None,fingerprint=None,scheduled=False):
    # Serialise with sample withdrawal so a snapshot whose result lands after
    # the withdrawal took effect can never include the withdrawn samples.
    conn.execute("SELECT pg_advisory_xact_lock(%s)",(SAMPLE_LOCK,))
    target=rail(conn,code)
    if scheduled:
        tracked=conn.execute("SELECT job_id FROM rail_recalculations WHERE rail_code=%s FOR UPDATE",
                             (code,)).fetchone()
        if tracked is None or tracked["job_id"]!=job_id:
            # A newer recalculation was queued while this job waited; the
            # superseded result must not add another snapshot.
            return {"status":"superseded","rail_code":code}
    samples,digest=clean_set(conn)
    if len(samples)<MIN_SAMPLES:
        if scheduled:
            conn.execute("UPDATE rail_recalculations SET status='waiting_samples',fingerprint=%s,job_id=NULL,"
                         "updated_at=now() WHERE rail_code=%s AND job_id=%s",(digest,code,job_id))
            return {"status":"waiting_samples","rail_code":code,"clean_samples":len(samples)}
        raise DomainError(409,"Fifteen approved hole-fit examples are required")
    inventory=conn.execute("SELECT s.* FROM spare_stock s LEFT JOIN stock_transfers t ON s.code=t.spare_code "
                           "WHERE t.spare_code IS NULL ORDER BY s.code").fetchall()
    candidates,metric=rank(target,inventory,samples)
    estimate=conn.execute("INSERT INTO rail_estimates(rail_code,candidates,training_digest,covariance,sample_codes) "
                          "VALUES (%s,%s,%s,%s,%s) RETURNING *",
                          (code,Jsonb(candidates),digest,Jsonb(metric),Jsonb([row["code"] for row in samples]))).fetchone()
    if scheduled:
        conn.execute("UPDATE rail_recalculations SET status='succeeded',fingerprint=%s,updated_at=now() "
                     "WHERE rail_code=%s AND job_id=%s",(digest,code,job_id))
    return estimate
