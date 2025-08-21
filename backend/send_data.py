import requests

BASE_URL = "http://127.0.0.1:8000"

# Tokens
INGEST_TOKEN = "ingest-dev-token"
ADMIN_TOKEN = "admin-dev-token"

# -----------------------------
# 1. Check health endpoint
# -----------------------------
print("🔍 Checking /health ...")
res = requests.get(f"{BASE_URL}/health")
print("Status:", res.status_code)
print("Response:", res.json())
print("-" * 40)

# -----------------------------
# 2. Ingest machine data
# -----------------------------
print("💾 Sending machine data to /ingest ...")
headers = {
    "X-API-Key": INGEST_TOKEN,
    "Content-Type": "application/json"
}
data = {
    "machine_id": "PC-01",
    "hostname": "test-machine",
    "os": "Linux",
    "ip": "127.0.0.1",
    "status": "healthy",
    "cpu_percent": 25.5,
    "mem_percent": 55.0,
    "disk_percent": 72.1,
    "issues": []
}
res = requests.post(f"{BASE_URL}/ingest", headers=headers, json=data)
print("Status:", res.status_code)
print("Response:", res.json())
print("-" * 40)

# -----------------------------
# 3. List all machines (admin)
# -----------------------------
print("📋 Fetching /machines ...")
headers = {
    "Authorization": f"Bearer {ADMIN_TOKEN}"
}
res = requests.get(f"{BASE_URL}/machines", headers=headers)
print("Status:", res.status_code)
print("Response:", res.json())
print("-" * 40)

# -----------------------------
# 4. Get details of one machine
# -----------------------------
print("🔎 Fetching /machines/PC-01 ...")
res = requests.get(f"{BASE_URL}/machines/PC-01", headers=headers)
print("Status:", res.status_code)
print("Response:", res.json())
print("-" * 40)

# -----------------------------
# 5. Export CSV
# -----------------------------
print("📂 Downloading /export.csv ...")
res = requests.get(f"{BASE_URL}/export.csv", headers=headers)
print("Status:", res.status_code)
if res.status_code == 200:
    with open("machines.csv", "wb") as f:
        f.write(res.content)
    print("✅ CSV saved as machines.csv")
else:
    print("❌ Failed to download CSV")
