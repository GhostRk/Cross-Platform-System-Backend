from __future__ import annotations

import os
import csv
import json
import io
import enum
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, Depends, Header, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from sqlalchemy import (
    create_engine, Column, String, Integer, DateTime, Float, Text, ForeignKey, Enum,
    func, select, desc, JSON as SA_JSON
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session

# ---------------------------
# Config & App
# ---------------------------
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./health.db")
INGEST_TOKEN = os.getenv("INGEST_TOKEN", "ingest-dev-token")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "admin-dev-token")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

app = FastAPI(title="System Health Backend", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# ---------------------------
# DB Models
# ---------------------------
class StatusEnum(str, enum.Enum): 
    healthy = "healthy"
    warning = "warning"
    critical = "critical"

class Machine(Base):
    __tablename__ = "machines"

    id = Column(Integer, primary_key=True, index=True)
    machine_id = Column(String(128), unique=True, index=True, nullable=False)
    hostname = Column(String(255), nullable=True)
    os = Column(String(128), nullable=True)
    last_ip = Column(String(64), nullable=True)
    first_seen = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    last_seen = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    checks = relationship("Check", back_populates="machine", cascade="all, delete-orphan")

class Check(Base):
    __tablename__ = "checks"

    id = Column(Integer, primary_key=True, index=True)
    machine_id = Column(String(128), ForeignKey("machines.machine_id", ondelete="CASCADE"), index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    status = Column(Enum(StatusEnum), nullable=False)

    cpu_percent = Column(Float, nullable=True)
    mem_percent = Column(Float, nullable=True)
    disk_percent = Column(Float, nullable=True)

    temp_c = Column(Float, nullable=True)

    services = Column(Text, nullable=True)  # JSON string list of {name, running: bool}
    issues = Column(Text, nullable=True)    # JSON string list of issue codes/strings
    raw = Column(Text, nullable=True)       # Raw payload (JSON string) for audit/debug

    machine = relationship("Machine", back_populates="checks")

# Create tables
Base.metadata.create_all(bind=engine)


class ServiceItem(BaseModel):
    name: str
    running: bool

class IngestPayload(BaseModel):
    machine_id: str = Field(..., max_length=128)
    hostname: Optional[str] = None
    os: Optional[str] = None
    ip: Optional[str] = None

    status: StatusEnum

    cpu_percent: Optional[float] = Field(None, ge=0, le=100)
    mem_percent: Optional[float] = Field(None, ge=0, le=100)
    disk_percent: Optional[float] = Field(None, ge=0, le=100)
    temp_c: Optional[float] = None

    services: Optional[List[ServiceItem]] = None
    issues: Optional[List[str]] = None
    extras: Optional[Dict[str, Any]] = None

class MachineSummary(BaseModel):
    machine_id: str
    hostname: Optional[str]
    os: Optional[str]
    last_ip: Optional[str]
    first_seen: datetime
    last_seen: datetime
    latest_status: Optional[StatusEnum]
    latest_check_time: Optional[datetime]
    cpu_percent: Optional[float] = None
    mem_percent: Optional[float] = None
    disk_percent: Optional[float] = None
    temp_c: Optional[float] = None
    issues: List[str] = []

class CheckOut(BaseModel):
    id: int
    created_at: datetime
    status: StatusEnum
    cpu_percent: Optional[float] = None
    mem_percent: Optional[float] = None
    disk_percent: Optional[float] = None
    temp_c: Optional[float] = None
    services: Optional[List[ServiceItem]] = None
    issues: Optional[List[str]] = None

# ---------------------------
# Auth dependencies
# ---------------------------

def require_ingest_token(x_api_key: str = Header(default=None, alias="X-API-Key")):
    if x_api_key != INGEST_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid ingest token")


def require_admin_token(authorization: Optional[str] = Header(default=None, alias="Authorization")):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1]
    if token != ADMIN_TOKEN:
        raise HTTPException(status_code=403, detail="Forbidden")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()



def _json_dumps_safe(data: Any) -> Optional[str]:
    if data is None:
        return None
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _json_loads_list(s: Optional[str]) -> List[Any]:
    if not s:
        return []
    try:
        val = json.loads(s)
        if isinstance(val, list):
            return val
        return []
    except Exception:
        return []


def _latest_checks_subq():
  
    from sqlalchemy import distinct
    return (
        select(
            Check.machine_id.label("machine_id"),
            func.max(Check.created_at).label("max_time")
        )
        .group_by(Check.machine_id)
        .subquery()
    )

@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}

@app.post("/ingest", dependencies=[Depends(require_ingest_token)])
def ingest(payload: IngestPayload, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    m: Machine | None = db.execute(select(Machine).where(Machine.machine_id == payload.machine_id)).scalar_one_or_none()
    if m is None:
        m = Machine(
            machine_id=payload.machine_id,
            hostname=payload.hostname,
            os=payload.os,
            last_ip=payload.ip,
            first_seen=now,
            last_seen=now,
        )
        db.add(m)
    else:
      
        if payload.hostname:
            m.hostname = payload.hostname
        if payload.os:
            m.os = payload.os
        if payload.ip:
            m.last_ip = payload.ip
        m.last_seen = now

    c = Check(
        machine_id=payload.machine_id,
        status=payload.status,
        cpu_percent=payload.cpu_percent,
        mem_percent=payload.mem_percent,
        disk_percent=payload.disk_percent,
        temp_c=payload.temp_c,
        services=_json_dumps_safe([s.model_dump() for s in payload.services] if payload.services else None),
        issues=_json_dumps_safe(payload.issues),
        raw=_json_dumps_safe(payload.model_dump())
    )
    db.add(c)
    db.commit()

    return {"ok": True, "machine_id": payload.machine_id, "check_id": c.id}

@app.get("/machines", response_model=List[MachineSummary], dependencies=[Depends(require_admin_token)])
def list_machines(
    db: Session = Depends(get_db),
    os_filter: Optional[str] = Query(default=None, alias="os"),
    status: Optional[StatusEnum] = Query(default=None),
    issue_contains: Optional[str] = Query(default=None, description="Substring to search in issue list"),
    q: Optional[str] = Query(default=None, description="Search machine_id or hostname"),
    sort: str = Query(default="-last_seen", description="Sort by one of: last_seen, first_seen, hostname, os; prefix with - for desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
):
    
    mq = select(Machine)

    if os_filter:
        mq = mq.where(Machine.os.ilike(f"%{os_filter}%"))
    if q:
        like = f"%{q}%"
        mq = mq.where((Machine.machine_id.ilike(like)) | (Machine.hostname.ilike(like)))

    # Sorting
    sort_map = {
        "last_seen": Machine.last_seen,
        "first_seen": Machine.first_seen,
        "hostname": Machine.hostname,
        "os": Machine.os,
    }
    desc_order = sort.startswith("-")
    sort_key = sort[1:] if desc_order else sort
    order_col = sort_map.get(sort_key, Machine.last_seen)
    mq = mq.order_by(desc(order_col) if desc_order else order_col)

    # Pagination
    offset = (page - 1) * page_size
    machines = db.execute(mq.offset(offset).limit(page_size)).scalars().all()

    # Get latest check per machine
    latest_sub = _latest_checks_subq()
    summaries: List[MachineSummary] = []

    if machines:
        ids = [m.machine_id for m in machines]
        cq = (
            select(Check)
            .join(latest_sub, (Check.machine_id == latest_sub.c.machine_id) & (Check.created_at == latest_sub.c.max_time))
            .where(Check.machine_id.in_(ids))
        )
        latest_map: Dict[str, Check] = {c.machine_id: c for c in db.execute(cq).scalars().all()}

        for m in machines:
            lc = latest_map.get(m.machine_id)
            issues = _json_loads_list(lc.issues) if lc else []
            if status and (lc is None or lc.status != status):
                continue  # filter by status
            if issue_contains and (not any(issue_contains.lower() in str(x).lower() for x in issues)):
                continue
            summaries.append(MachineSummary(
                machine_id=m.machine_id,
                hostname=m.hostname,
                os=m.os,
                last_ip=m.last_ip,
                first_seen=m.first_seen,
                last_seen=m.last_seen,
                latest_status=lc.status if lc else None,
                latest_check_time=lc.created_at if lc else None,
                cpu_percent=lc.cpu_percent if lc else None,
                mem_percent=lc.mem_percent if lc else None,
                disk_percent=lc.disk_percent if lc else None,
                temp_c=lc.temp_c if lc else None,
                issues=issues,
            ))

    return summaries

@app.get("/machines/{machine_id}", dependencies=[Depends(require_admin_token)])
def machine_details(
    machine_id: str,
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=1000)
):
    m = db.execute(select(Machine).where(Machine.machine_id == machine_id)).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Machine not found")

    latest_sub = _latest_checks_subq()
    lc = db.execute(
        select(Check)
        .join(latest_sub, (Check.machine_id == latest_sub.c.machine_id) & (Check.created_at == latest_sub.c.max_time))
        .where(Check.machine_id == machine_id)
    ).scalar_one_or_none()

    checks = db.execute(
        select(Check).where(Check.machine_id == machine_id).order_by(desc(Check.created_at)).limit(limit)
    ).scalars().all()

    def parse_check(c: Check) -> Dict[str, Any]:
        return {
            "id": c.id,
            "created_at": c.created_at,
            "status": c.status,
            "cpu_percent": c.cpu_percent,
            "mem_percent": c.mem_percent,
            "disk_percent": c.disk_percent,
            "temp_c": c.temp_c,
            "services": _json_loads_list(c.services),
            "issues": _json_loads_list(c.issues),
        }

    return {
        "machine": {
            "machine_id": m.machine_id,
            "hostname": m.hostname,
            "os": m.os,
            "last_ip": m.last_ip,
            "first_seen": m.first_seen,
            "last_seen": m.last_seen,
        },
        "latest": parse_check(lc) if lc else None,
        "history": [parse_check(c) for c in checks]
    }

@app.get("/export.csv", dependencies=[Depends(require_admin_token)])
def export_csv(
    db: Session = Depends(get_db),
    os_filter: Optional[str] = Query(default=None, alias="os"),
    status: Optional[StatusEnum] = Query(default=None),
    issue_contains: Optional[str] = Query(default=None),
):
    # Reuse list_machines logic but without pagination
    mq = select(Machine)
    if os_filter:
        mq = mq.where(Machine.os.ilike(f"%{os_filter}%"))

    machines = db.execute(mq).scalars().all()

    latest_sub = _latest_checks_subq()
    summaries: List[MachineSummary] = []

    if machines:
        ids = [m.machine_id for m in machines]
        cq = (
            select(Check)
            .join(latest_sub, (Check.machine_id == latest_sub.c.machine_id) & (Check.created_at == latest_sub.c.max_time))
            .where(Check.machine_id.in_(ids))
        )
        latest_map: Dict[str, Check] = {c.machine_id: c for c in db.execute(cq).scalars().all()}

        for m in machines:
            lc = latest_map.get(m.machine_id)
            issues = _json_loads_list(lc.issues) if lc else []
            if status and (lc is None or lc.status != status):
                continue
            if issue_contains and (not any(issue_contains.lower() in str(x).lower() for x in issues)):
                continue
            summaries.append(MachineSummary(
                machine_id=m.machine_id,
                hostname=m.hostname,
                os=m.os,
                last_ip=m.last_ip,
                first_seen=m.first_seen,
                last_seen=m.last_seen,
                latest_status=lc.status if lc else None,
                latest_check_time=lc.created_at if lc else None,
                cpu_percent=lc.cpu_percent if lc else None,
                mem_percent=lc.mem_percent if lc else None,
                disk_percent=lc.disk_percent if lc else None,
                temp_c=lc.temp_c if lc else None,
                issues=issues,
            ))

    # Build CSV
    headers = [
        "machine_id","hostname","os","last_ip","first_seen","last_seen",
        "latest_status","latest_check_time","cpu_percent","mem_percent","disk_percent","temp_c","issues"
    ]

    def iter_rows():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(headers)
        yield buffer.getvalue()
        buffer.seek(0); buffer.truncate(0)
        for s in summaries:
            row = [
                s.machine_id,
                s.hostname or "",
                s.os or "",
                s.last_ip or "",
                s.first_seen.isoformat(),
                s.last_seen.isoformat(),
                s.latest_status.value if s.latest_status else "",
                s.latest_check_time.isoformat() if s.latest_check_time else "",
                s.cpu_percent if s.cpu_percent is not None else "",
                s.mem_percent if s.mem_percent is not None else "",
                s.disk_percent if s.disk_percent is not None else "",
                s.temp_c if s.temp_c is not None else "",
                ";".join(map(str, s.issues)) if s.issues else "",
            ]
            writer.writerow(row)
            yield buffer.getvalue()
            buffer.seek(0); buffer.truncate(0)

    return StreamingResponse(iter_rows(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=machines.csv"})

