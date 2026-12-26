"""Run with python -m pytest. All writes and model calls stay in the test environment."""

import json
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from server import app, documents, models, retrieve


@pytest.fixture
def client(monkeypatch):
    with tempfile.TemporaryDirectory(dir=app.ROOT) as root:
        monkeypatch.setattr(app, "DATA", Path(root))
        monkeypatch.setattr(
            app, "connection", models.Connection("https://api.openai.com/v1", "", "")
        )
        monkeypatch.setattr(app, "embedding", models.default())
        monkeypatch.setattr(app, "tickets", {})
        monkeypatch.setenv("COURSE_DEMO", "1")
        with TestClient(
            app.app, base_url="http://localhost", headers={"X-Course-App": "1"}
        ) as api:
            yield api


def upload(client, cid, name, content):
    return client.post(f"/api/courses/{cid}/files", files={"file": (name, content)})


def test_demo_locations(client):
    base = "/api/courses/demo"
    details = client.get(base).json()
    sources = [f["id"] for f in details["files"]]
    search = client.post(
        base + "/search", json={"sources": sources, "query": "瀑布模型"}
    ).json()
    assert [r["number"] for r in search["items"]] == [12, 8, 3, 6]
    assert (
        client.post(
            base + "/search", json={"sources": ["sample2"], "query": "瀑布模型"}
        ).json()["count"]
        == 0
    )
    assert (
        client.post(
            base + "/search", json={"sources": [], "query": "瀑布模型"}
        ).status_code
        == 422
    )
    assert (
        client.get("/api/files/sample0/pages/12?q=瀑布模型").content[:4] == b"\x89PNG"
    )
    assert client.get("/api/files/sample0/pages/0").status_code == 404
    assert client.get("/api/files/sample0/pages/25").status_code == 404
    assert (
        client.get("/api/files/sample0").content
        == (app.ROOT / "samples/软件工程导论.pdf").read_bytes()
    )
    assert (
        client.post(base + "/map", json={"sources": sources}).json()["branches"][3][
            "children"
        ][0]
        == "基础概念"
    )


def test_upload_isolation_persistence_and_cleanup(client):
    cid = client.post("/api/courses", json={"name": "独立课程"}).json()["id"]
    assert (
        client.patch("/api/courses/" + cid, json={"name": "课程二"}).status_code == 200
    )
    base = f"/api/courses/{cid}"
    result = upload(
        client,
        cid,
        "实验.md",
        "文件第一段\n课程的实验内容\n\f第二段\n示例描述与课程反馈。".encode(),
    ).json()
    assert result["total"] == 2
    sid = result["id"]
    body = {"sources": [sid], "query": "课程反馈"}
    hits = client.post(base + "/search", json=body).json()["items"]
    assert len(hits) == 1 and hits[0]["number"] == 2 and hits[0]["kind"] == "section"
    assert client.post("/api/courses/demo/ask", json=body).status_code == 409
    body["chat"] = "example0"
    assert client.post(base + "/ask", json=body).status_code == 404
    del body["chat"]
    response = client.post(base + "/ask", json=body).json()
    assert "示例描述" in response["answer"] and response["refs"][0]["source"] == sid
    body["chat"] = response["chat"]
    assert client.post(base + "/ask", json=body).json()["chat"] == body["chat"]
    app.initialize()
    assert len(client.get("/api/chats/" + body["chat"]).json()) == 2
    assert client.delete(base).status_code == 200
    assert client.get("/api/files/" + sid).status_code == 404
    assert not (app.DATA / sid).exists()
    assert client.get("/api/chats/" + body["chat"]).json() == []


def test_model_compatibility(client, monkeypatch):
    calls = []

    class Response:
        is_success = True

        def json(self):
            content = "只引用课件 [1]，错误引用 [96]"
            if "思维导图" in calls[-1][1]["json"]["messages"][0]["content"]:
                content = json.dumps(
                    {
                        "root": "测试",
                        "branches": [{"label": "分析", "children": ["学习"]}],
                    }
                )
            return {"choices": [{"message": {"content": content}}]}

    def fake(url, **kwargs):
        calls.append((url, kwargs))
        return Response()

    monkeypatch.setattr(models.httpx, "post", fake)

    class Catalog:
        is_success = True

        def json(self):
            return {"data": [{"id": "campus-test"}]}

    monkeypatch.setattr(models.httpx, "get", lambda *a, **kw: Catalog())
    form = {
        "base": "https://example.org/v1/chat/completions",
        "model": "campus-test",
        "key": "local-fixture",
    }
    assert client.post("/api/model", json=form).status_code == 400
    form["ticket"] = client.post("/api/model/test", json=form).json()["ticket"]
    for change in ({"key": "other"}, {"kind": "embedding"}, {"model": "missing"}):
        assert client.post("/api/model", json=form | change).status_code == 400
    assert not client.get("/api/model").json()["enabled"]
    assert client.post("/api/model", json=form).status_code == 200
    assert form["key"] not in client.get("/api/model").text
    assert (
        client.post(
            "/api/model",
            json={**form, "base": "https://other.example.org/v1", "key": ""},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/model", json={**form, "base": "http://example.org/v1"}
        ).status_code
        == 400
    )
    data = {"sources": ["sample0"], "query": "瀑布模型"}
    result = client.post("/api/courses/demo/ask", json=data).json()
    assert "[96]" not in result["answer"] and "[1]" in result["answer"]
    assert calls[-1][0] == form["base"]
    kwargs = calls[-1][1]
    assert kwargs["headers"]["Authorization"] == "Bearer " + form["key"]
    assert kwargs["json"]["model"] == form["model"]
    assert "软件工程导论.pdf" in str(kwargs["json"]) and ".pptx" not in str(
        kwargs["json"]
    )
    assert client.post("/api/courses/demo/map", json=data).json()["root"] == "测试"
    assert client.delete("/api/model").json()["enabled"] is False


def test_empty_or_invalid(client):
    before = list(app.DATA.iterdir())
    assert upload(client, "demo", "invalid.pdf", b"not a pdf").status_code == 422
    assert upload(client, "demo", "bad.exe", b"bad").status_code == 400
    assert upload(client, "demo", "bad.docx", b"bad").status_code == 422
    assert list(app.DATA.iterdir()) == before
    assert client.post("/api/courses", json={"name": "  "}).status_code == 422
    assert (
        client.post(
            "/api/courses",
            json={"name": "课程"},
            headers={"origin": "https://example.org"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/courses/demo/ask", json={"query": "企鹅迁徙", "sources": ["sample0"]}
        ).json()["refs"]
        == []
    )


@pytest.mark.parametrize(
    "name,expected", [("第2章 软件过程模型.pptx", 8), ("软件工程习题集.docx", 3)]
)
def test_modern_office(client, monkeypatch, name, expected):
    file = app.ROOT / "samples" / name
    if documents.office_bin():
        result = upload(client, "demo", name, file.read_bytes()).json()
        assert result["mode"] == "pdf"
        body = {"sources": [result["id"]], "query": "瀑布模型"}
        assert (
            client.post("/api/courses/demo/search", json=body).json()["items"][0][
                "number"
            ]
            == expected
        )
        assert (
            client.get(f"/api/files/{result['id']}/pages/{expected}").status_code == 200
        )
    monkeypatch.setattr(documents, "office_bin", lambda: None)
    fallback = upload(client, "demo", name, file.read_bytes()).json()
    assert fallback["mode"] == "text" and fallback["searchable"] > 0
    assert (
        client.post(
            "/api/courses/demo/search",
            json={"sources": [fallback["id"]], "query": "瀑布模型"},
        ).json()["count"]
        == 1
    )


@pytest.mark.skipif(not documents.office_bin(), reason="Needs LibreOffice")
@pytest.mark.parametrize(
    "name,fmt", [("第2章 软件过程模型.pptx", "ppt"), ("软件工程习题集.docx", "doc")]
)
def test_legacy_office(client, name, fmt):
    path = app.ROOT / "samples" / name
    profile = app.DATA / "convert"
    subprocess.run(
        [
            documents.office_bin(),
            "-env:UserInstallation=" + profile.as_uri(),
            "--headless",
            "--convert-to",
            fmt,
            "--outdir",
            str(app.DATA),
            str(path),
        ],
        check=True,
        timeout=90,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    legacy = (app.DATA / path.name).with_suffix("." + fmt)
    result = upload(client, "demo", legacy.name, legacy.read_bytes()).json()
    assert result["mode"] == "pdf" and result["searchable"] > 0
    assert (
        client.post(
            "/api/courses/demo/search",
            json={"sources": [result["id"]], "query": "瀑布模型"},
        ).json()["count"]
        > 0
    )


def test_chinese_line_wrap():
    pages = [
        dict(
            name="test.pdf",
            kind="page",
            source="1",
            number=23,
            text="过 程：测\n试验证 AI",
        )
    ]
    assert retrieve.search(pages, "测试验证")["items"][0]["number"] == 23
    assert retrieve.occurrences("obtain AI 强化", "ai") == 1
    assert retrieve.occurrences("⽂档", "文档") == 1


def test_definition_summary_and_specificity():
    texts = [
        "如何理解系统设计\n• 系统设计是把需求转化为方案的过程。",
        "系统设计的关注点\n接口\n模块\n依赖",
        "本章小结\n• 开发团队需要根据需求识别基本职责，明确模块边界和接口契约。",
        "系统设计的讨论\n" + "这是关于系统设计的讨论材料。" * 50,
    ]
    pages = [
        dict(name="教材.pdf", kind="page", source="1", number=i, text=t)
        for i, t in enumerate(texts, 1)
    ]
    assert retrieve.rank(pages, "什么是系统设计？")[0]["number"] == 1
    assert retrieve.rank(pages, "系统设计的关注点是什么？")[0]["number"] == 2
    assert retrieve.rank(pages, "请概括所选资料的主要内容")[0]["number"] == 3


def test_chat_completions_transport():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    received = []

    class LocalAPI(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers.get("Authorization"), body))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"choices":[{"message":{"content":"OK"}}]}')

    with HTTPServer(("127.0.0.1", 0), LocalAPI) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}/v1"
            model = models.Connection(base, "test", "fixture")
            assert model.complete([dict(role="user", content="test")]) == "OK"
            assert received[0][0:2] == ("/v1/chat/completions", "Bearer fixture")
            assert received[0][2]["model"] == "test"
        finally:
            server.shutdown()
            thread.join()


def test_vector_cache_and_scope(client, monkeypatch):
    calls = []

    def embed(self, texts):
        calls.append(texts)
        return [[1.0, 0.0] if "果树" in t else [0.0, 1.0] for t in texts]

    monkeypatch.setattr(models.Connection, "embed", embed)
    monkeypatch.setattr(models.Connection, "discover", lambda self: ["embed"])
    f = {
        "kind": "embedding",
        "base": "https://example.org",
        "model": "embed",
        "key": "demo",
    }
    test = client.post("/api/model/test", json=f).json()
    assert test["base"] == "https://example.org/v1"
    f["ticket"] = test["ticket"]
    config = client.post("/api/model", json=f).json()
    assert config["embedding"]["enabled"] and not config["enabled"]
    assert client.post("/api/model", json=f).status_code == 400
    sid = upload(client, "demo", "a.txt", "果树开花\f费用失控".encode()).json()["id"]
    data = {"sources": [sid], "query": "预算超支"}
    url = "/api/courses/demo/search"
    assert client.post(url, json=data | {"local": True}).json()["count"] == 0
    hits = client.post(url, json=data).json()
    assert hits["items"][0]["number"] == 2 and hits["count"] == 1
    assert calls[-1] == ["果树开花", "费用失控"]
    n = len(calls)
    assert (
        client.post("/api/courses/demo/ask", json=data).json()["refs"][0]["number"] == 2
    )
    assert len(calls) == n + 1
    client.delete("/api/files/" + sid)
    with app.database() as db:
        assert not db.execute("SELECT * FROM vectors").fetchall()
    assert not client.delete("/api/model?kind=embedding").json()["embedding"]["enabled"]


def test_embedding_response(monkeypatch):
    conn = models.Connection("https://example.org/v1", "demo", "test")
    rows = [{"index": 1, "embedding": [0, 3]}, {"index": 0, "embedding": [2, 0]}]
    monkeypatch.setattr(models.Connection, "request", lambda *args: {"data": rows})
    assert conn.embed(["a", "b"]) == [[1, 0], [0, 1]]
    rows[0]["embedding"] = [0, 0]
    with pytest.raises(app.HTTPException):
        conn.embed(["a", "b"])
