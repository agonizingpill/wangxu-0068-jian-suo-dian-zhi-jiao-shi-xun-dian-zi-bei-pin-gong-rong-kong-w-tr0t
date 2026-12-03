"""Schedule automated rail re-estimation without duplicate background jobs."""
from core.errors import DomainError
from core.jobs import enqueue
from domain.hole_history import clean_set

MIN_SAMPLES=15
SAMPLE_LOCK=884302


def _track(conn,rail_code):
    return conn.execute("SELECT * FROM rail_recalculations WHERE rail_code=%s FOR UPDATE",(rail_code,)).fetchone()


def _job_status(conn,job_id):
    if job_id is None:
        return None
    row=conn.execute("SELECT status FROM jobs WHERE id=%s",(job_id,)).fetchone()
    return row["status"] if row else None


def schedule(conn,rail_code):
    """Queue at most one recalculation for the current clean sample set.

    With fewer than fifteen clean examples the rail is parked in
    ``waiting_samples`` instead of failing.  Replaying a withdrawal or
    re-recording samples that leave the clean set unchanged never creates a
    second queued job for the same rail; only an unchanged *failed* attempt is
    retried.
    """
    conn.execute("SELECT pg_advisory_xact_lock(%s)",(SAMPLE_LOCK,))
    if not conn.execute("SELECT 1 FROM trainer_rails WHERE code=%s",(rail_code,)).fetchone():
        raise DomainError(404,"Training rack rail not found")
    samples,digest=clean_set(conn)
    count=len(samples)
    tracked=_track(conn,rail_code)
    if count<MIN_SAMPLES:
        if tracked is None:
            conn.execute("INSERT INTO rail_recalculations(rail_code,fingerprint,status) VALUES (%s,%s,'waiting_samples')",
                         (rail_code,digest))
        elif tracked["status"]!="waiting_samples" or tracked["fingerprint"]!=digest or tracked["job_id"] is not None:
            conn.execute("UPDATE rail_recalculations SET fingerprint=%s,job_id=NULL,status='waiting_samples',updated_at=now() "
                         "WHERE rail_code=%s",(digest,rail_code))
        return {"rail_code":rail_code,"status":"waiting_samples","clean_samples":count,"required_samples":MIN_SAMPLES}
    if tracked is not None and tracked["status"]=="queued":
        # The pending worker reads the newest clean set itself, so only the
        # fingerprint needs refreshing.  A failed attempt may be retried.
        if _job_status(conn,tracked["job_id"]) in {"queued","succeeded"}:
            if tracked["fingerprint"]!=digest:
                conn.execute("UPDATE rail_recalculations SET fingerprint=%s,updated_at=now() WHERE rail_code=%s",
                             (digest,rail_code))
            return {"rail_code":rail_code,"status":"queued","job_id":tracked["job_id"]}
    if tracked is not None and tracked["status"]=="succeeded" and tracked["fingerprint"]==digest:
        return {"rail_code":rail_code,"status":"succeeded","job_id":tracked["job_id"]}
    job=enqueue(conn,"rank_spares",{"code":rail_code,"fingerprint":digest,"scheduled":True})
    conn.execute("INSERT INTO rail_recalculations(rail_code,fingerprint,job_id,status) VALUES (%s,%s,%s,'queued') "
                 "ON CONFLICT (rail_code) DO UPDATE SET fingerprint=EXCLUDED.fingerprint,"
                 "job_id=EXCLUDED.job_id,status='queued',updated_at=now()",(rail_code,digest,job["id"]))
    return {"rail_code":rail_code,"status":"queued","job_id":job["id"]}


def resume_waiting(conn):
    """Retry rails parked for clean samples once examples are re-recorded."""
    rows=conn.execute("SELECT rail_code FROM rail_recalculations WHERE status='waiting_samples' "
                      "ORDER BY rail_code").fetchall()
    return [schedule(conn,row["rail_code"]) for row in rows]
