# System Health Backend

A FastAPI backend for ingesting, storing, and monitoring system health data from multiple machines. Data is stored in a SQLite database and can be queried, exported, and managed via REST API endpoints.

## Features
- Ingest health data from agents (CPU, memory, disk, temperature, services, issues, etc.)
- List and filter machines with latest health status
- View machine details and check history
- Export machine health summary as CSV
- Token-based authentication for ingest and admin endpoints

## Technologies Used
- Python 3.11+
- FastAPI
- SQLAlchemy
- Pydantic
- SQLite (default, configurable)

## Setup
1. **Clone the repository**
   ```sh
   git clone <your-repo-url>
   cd backend
   ```
2. **Install dependencies**
   ```sh
   pip install fastapi sqlalchemy pydantic uvicorn
   ```
3. **Run the server**
   ```sh
   uvicorn app:app --reload
   ```
   The API will be available at `http://localhost:8000`.

## Environment Variables
- `DATABASE_URL`: Database connection string (default: `sqlite:///./health.db`)
- `INGEST_TOKEN`: Token required for ingest endpoint (default: `ingest-dev-token`)
- `ADMIN_TOKEN`: Token required for admin endpoints (default: `admin-dev-token`)

## API Endpoints
### Health Check
- `GET /health` — Returns API status

### Ingest Data
- `POST /ingest` — Ingest health data from agent
  - Header: `X-API-Key: <INGEST_TOKEN>`
  - Body: See example below

### List Machines
- `GET /machines` — List machines and latest status
  - Header: `Authorization: Bearer <ADMIN_TOKEN>`
  - Query params: `status`, `os`, `issue_contains`, `q`, `sort`, `page`, `page_size`

### Machine Details
- `GET /machines/{machine_id}` — Get details and check history for a machine
  - Header: `Authorization: Bearer <ADMIN_TOKEN>`

### Export CSV
- `GET /export.csv` — Export machine health summary as CSV
  - Header: `Authorization: Bearer <ADMIN_TOKEN>`

## Example cURL Commands
**Ingest from agent:**
```sh
curl -X POST http://localhost:8000/ingest \
  -H "X-API-Key: ingest-dev-token" \
  -H "Content-Type: application/json" \
  -d '{
        "machine_id": "WIN-BOX-01",
        "hostname": "workstation-01",
        "os": "Windows 11 Pro",
        "ip": "10.0.0.5",
        "status": "warning",
        "cpu_percent": 84.5,
        "mem_percent": 71.2,
        "disk_percent": 92.0,
        "temp_c": 78.2,
        "services": [{"name":"sshd","running":false}],
        "issues": ["disk_space_low", "ssh_down"],
        "extras": {"battery_health":"poor"}
      }'
```

**List machines (admin):**
```sh
curl -H "Authorization: Bearer admin-dev-token" "http://localhost:8000/machines?status=warning&os=Windows"
```

**Export CSV (admin):**
```sh
curl -H "Authorization: Bearer admin-dev-token" -L "http://localhost:8000/export.csv" -o machines.csv
```

## License
MIT
