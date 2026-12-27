"""The whole app, with a scripted model: no API calls."""
import json

from fastapi.testclient import TestClient
from generate_data import main as generate
from test_graph import FakeModel

from triage.web.app import create_app

HEADERS = {"X-Triage": "1"}


def lines(response):
    return [json.loads(x) for x in response.text.splitlines()]


def test_upload_approve_download(tmp_path):
    generate(tmp_path)
    model = FakeModel([[{"op": "quarantine_rows"}]])
    client = TestClient(create_app(model, tmp_path / "out"), base_url="http://localhost")
    data = (tmp_path / "data/inbox/project_x_020.xlsx").read_bytes()
    files = {"file": ("../../evil name.xlsx", data)}

    assert client.get("/").status_code == 200
    assert client.post("/api/runs", files=files).status_code == 403  # no header

    result = lines(client.post("/api/runs", files=files, headers=HEADERS))[-1]["result"]
    assert result["waiting"] and result["preview"]["rows"]
    url = f"/api/runs/{result['id']}/decision"
    done = lines(client.post(url, json={"approve": True}, headers=HEADERS))[-1]["result"]
    assert done["decision"] == "approved" and "evil_name_fixed.xlsx" in done["files"]
    assert client.post(url, json={"approve": True}, headers=HEADERS).status_code == 409
    assert client.get(f"/api/runs/{result['id']}/files/evil_name.eml").status_code == 200


def test_bad_uploads(tmp_path):
    client = TestClient(create_app(FakeModel([]), tmp_path), base_url="http://localhost")
    post = lambda name, data: client.post("/api/runs", files={"file": (name, data)}, headers=HEADERS)
    assert post("a.csv", b"x").status_code == 400
    assert "failure" in lines(post("broken.xlsx", b"not a spreadsheet"))[-1]
