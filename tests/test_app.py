import sys
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as mod

client = TestClient(mod.app)

def test_pixelbatch():
    assert client.get("/").status_code == 200
    st = client.get("/api/state").json()
    assert len(st["inputs"]) >= 3 and len(st["presets"]) >= 3
    r = client.post("/api/process", data={"width": 640, "fmt": "WEBP", "quality": 80, "brightness": 1.05, "contrast": 1.05, "rotate": 0, "watermark": "Test", "prefix": "qa_"})
    assert r.status_code == 200 and r.json()["processed"] >= 3
    z = client.get("/api/export-zip")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"

if __name__ == "__main__":
    test_pixelbatch()
    print("PIXELBATCH STUDIO TESTS PASSED")
