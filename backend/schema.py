# schemas.py
from pydantic import BaseModel
from enum import Enum

# Enum for machine status
class StatusEnum(str, Enum):
    healthy = "healthy"
    warning = "warning"
    critical = "critical"

# Model for machine data
class MachineIngest(BaseModel):
    machine_id: str
    hostname: str
    os: str
    ip: str
    status: StatusEnum
    cpu_percent: float
    mem_percent: float
    disk_percent: float
    issues: list[str]
