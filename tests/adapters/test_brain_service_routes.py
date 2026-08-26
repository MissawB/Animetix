import os

from fastapi.testclient import TestClient

# brain_service.py calls sys.exit(1) at import if BRAIN_API_KEY is missing.
# setdefault avoids clobbering a real key from the environment / CI secrets.
os.environ.setdefault("BRAIN_API_KEY", "test-env-key-12345")

from adapters.inference.brain_service import (  # noqa: E402
    app,
)

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
