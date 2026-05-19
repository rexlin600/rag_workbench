from fastapi.testclient import TestClient
from src.main import app

client = TestClient(app, raise_server_exceptions=True)
try:
    resp = client.get("/api/v1/evaluations")
    print(resp.status_code)
except Exception as e:
    import traceback
    traceback.print_exc()
