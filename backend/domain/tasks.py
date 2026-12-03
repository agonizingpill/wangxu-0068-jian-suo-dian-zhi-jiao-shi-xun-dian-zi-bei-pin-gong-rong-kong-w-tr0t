"""Execute worker tasks for mounting-hole compatibility."""
from core.errors import DomainError
from domain.estimates import calculate


def run(conn,kind,payload,job_id=None):
    if kind=="rank_spares":
        return calculate(conn,payload["code"],job_id=job_id,fingerprint=payload.get("fingerprint"),
                         scheduled=bool(payload.get("scheduled")))
    raise DomainError(422,"Unknown rail compatibility task")
