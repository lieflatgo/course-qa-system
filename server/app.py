import hashlib
import json
import os
import shutil
import sqlite3
import time
import uuid
from contextlib import contextmanager, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import documents, retrieve, models, rag

ROOT = documents.ROOT
DATA = Path(os.environ.get("COURSE_DATA", ROOT / "data")).resolve()
connection = models.default()
embedding = models.default()
tickets = {}


def uid():
    return uuid.uuid4().hex


@contextmanager
def database():
    db = sqlite3.connect(DATA / "courses.sqlite", timeout=12)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def rows(db, query, *args):
    return [dict(r) for r in db.execute(query, args)]


def one(db, query, *args):
    row = db.execute(query, args).fetchone()
    if not row:
        raise HTTPException(404, "课程、资料或对话不存在，请刷新后重试。")
    return dict(row)


def add_file(db, course, sid, name, parsed):
    kind, mode, pages = parsed
    doc = dict(
        id=sid,
        name=name,
        kind=kind,
        mode=mode,
        total=len(pages),
        searchable=sum(1 for text, _, _ in pages if text.strip()),
    )
    db.execute(
        "INSERT INTO files VALUES(:id,:course,:name,:kind,:mode,:total,:searchable)",
        doc | {"course": course},
    )
    db.executemany(
        "INSERT INTO pages VALUES(?,?,?,?,?)",
        [(sid, i, *page) for i, page in enumerate(pages, 1)],
    )
    return doc


def seed(db):
    cid = "demo"
    db.execute("INSERT INTO courses VALUES(?,?,?)", (cid, "软件工程", time.time()))
    files = [
        "软件工程导论.pdf",
        "第2章 软件过程模型.pptx",
        "第3章 需求分析.pptx",
        "软件工程习题集.docx",
        "期末复习重点.pdf",
    ]
    for i, name in enumerate(files):
        sid = f"sample{i}"
        folder = DATA / sid
        folder.mkdir(exist_ok=True)
        source = ROOT / "samples" / name
        shutil.copyfile(source, folder / ("source" + source.suffix))
        dest = folder / "source.pdf"
        shutil.copyfile(source.with_suffix(".pdf"), dest)
        _, mode, pages = documents.extract(dest)
        add_file(
            db,
            cid,
            sid,
            name,
            ("slide" if name.endswith(".pptx") else "page", mode, pages),
        )
    conversations = [
        (
            "瀑布模型的优缺点",
            "瀑布模型有哪些优缺点？适用于什么场景？",
            "**瀑布模型**将软件开发划分为依次进行的阶段，上一阶段的输出是下一阶段的输入。[1]\n\n"
            "**主要优点**\n\n- 阶段划分清晰，便于制定计划和管理进度。\n- 文档完整，方便团队交接和后续维护。[2]\n\n"
            "**主要缺点**\n\n- 需求变更成本高，回到前一阶段往往需要返工。\n- 用户反馈较晚，问题可能到测试阶段才暴露。[2]\n\n"
            "**适用场景**\n\n适合需求明确且稳定、技术成熟，或对文档和阶段评审有严格要求的项目。[3]",
            [(0, 12), (1, 8), (4, 6)],
        ),
        (
            "软件生命周期的各个阶段",
            "软件生命周期包含哪些典型活动？",
            "可行性研究、需求分析、设计、编码、测试与维护。[1]",
            [(0, 6)],
        ),
        (
            "需求分析的主要任务",
            "需求分析的主要任务是什么？",
            "明确用户期望的功能和约束，区分功能需求和非功能需求。[1]",
            [(0, 17)],
        ),
        (
            "黑盒测试与白盒测试",
            "黑盒测试和白盒测试有什么区别？",
            "黑盒测试依据输入输出和规格说明设计用例，白盒测试依据程序内部结构选择路径。[1]",
            [(0, 22)],
        ),
    ]
    for index, (title, q, a, locations) in enumerate(conversations):
        chat = f"example{index}"
        refs = [
            retrieve.ref(
                one(
                    db,
                    """SELECT p.*, f.kind, f.name FROM pages p JOIN files f
            ON p.source=f.id WHERE source=? AND number=?""",
                    f"sample{i}",
                    n,
                )
            )
            for i, n in locations
        ]
        db.execute(
            "INSERT INTO chats VALUES(?,?,?,?)", (chat, cid, title, time.time() - index)
        )
        db.execute(
            "INSERT INTO turns VALUES(?,?,?,?,?,?)",
            (uid(), chat, q, a, json.dumps(refs), "示例"),
        )


def initialize():
    DATA.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS courses (id TEXT PRIMARY KEY,name TEXT,created REAL);
        CREATE TABLE IF NOT EXISTS files (id TEXT PRIMARY KEY,course TEXT REFERENCES courses ON DELETE CASCADE,
            name TEXT,kind TEXT,mode TEXT,total INTEGER,searchable INTEGER);
        CREATE TABLE IF NOT EXISTS pages (source TEXT REFERENCES files ON DELETE CASCADE,number INTEGER,
            text TEXT,width REAL,height REAL,PRIMARY KEY(source,number));
        CREATE TABLE IF NOT EXISTS vectors (space TEXT,source TEXT REFERENCES files ON DELETE CASCADE,
            number INTEGER,part INTEGER,vector BLOB,PRIMARY KEY(space,source,number,part));
        CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY,course TEXT REFERENCES courses ON DELETE CASCADE,
            title TEXT,updated REAL);
        CREATE TABLE IF NOT EXISTS turns (id TEXT PRIMARY KEY,chat TEXT REFERENCES chats ON DELETE CASCADE,
            question TEXT,answer TEXT,refs TEXT,mode TEXT);
        """)
        if not db.execute("PRAGMA user_version").fetchone()[0]:
            if os.getenv("COURSE_DEMO", "1") == "1":
                seed(db)
            db.execute("PRAGMA user_version=1")


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
# 默认只信任本机 Host。确需用局域网地址或域名访问时，
# 可用 COURSE_ALLOWED_HOSTS=192.168.1.10,course.local 追加（逗号分隔），
# 但本应用没有登录鉴权，追加前请先想清楚谁能打开这个页面。
_extra_hosts = [
    h.strip() for h in os.getenv("COURSE_ALLOWED_HOSTS", "").split(",") if h.strip()
]
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "[::1]", *_extra_hosts],
)


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if (
            origin
            and origin != str(request.base_url).rstrip("/")
            and origin not in {"http://127.0.0.1:5173", "http://localhost:5173"}
        ):
            return JSONResponse({"detail": "只允许本机应用访问。"}, 403)
        if request.headers.get("x-course-app") != "1":
            return JSONResponse({"detail": "请求来源不受支持。"}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def bad_request(request, exc):
    return JSONResponse({"detail": "请检查输入内容和长度。"}, 422)


class Name(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60)


class Scope(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    sources: list[str] = Field(min_length=1, max_length=500)
    query: str = Field(default="", max_length=100)
    local: bool = False


class Question(Scope):
    query: str = Field(min_length=1, max_length=3000)
    chat: str | None = None


def selected(db, course, scope):
    ids = list(dict.fromkeys(scope.sources))
    allowed = {
        r[0] for r in db.execute("SELECT id FROM files WHERE course=?", (course,))
    }
    if not set(ids) <= allowed:
        raise HTTPException(409, "所选资料已变更，请刷新。")
    return rows(
        db,
        """SELECT p.source,p.number,p.text,f.name,f.kind FROM pages p JOIN files f
        ON f.id=p.source WHERE f.course=? AND p.text!='' AND p.source IN ("""
        + ",".join("?" * len(ids))
        + ") ORDER BY f.rowid,p.number",
        course,
        *ids,
    )


@app.get("/api/courses")
def courses():
    with database() as db:
        return rows(
            db,
            """SELECT c.*,(SELECT COUNT(*) FROM files f WHERE f.course=c.id) AS total
            FROM courses c ORDER BY c.created DESC""",
        )


@app.post("/api/courses")
def create(body: Name):
    with database() as db:
        cid = uid()
        db.execute("INSERT INTO courses VALUES(?,?,?)", (cid, body.name, time.time()))
        return {"id": cid}


@app.get("/api/courses/{cid}")
def detail(cid: str):
    with database() as db:
        course = one(db, "SELECT * FROM courses WHERE id=?", cid)
        return course | {
            "files": rows(db, "SELECT * FROM files WHERE course=? ORDER BY rowid", cid),
            "chats": rows(
                db, "SELECT * FROM chats WHERE course=? ORDER BY updated DESC", cid
            ),
        }


@app.patch("/api/courses/{cid}")
def rename(cid: str, body: Name):
    with database() as db:
        db.execute("UPDATE courses SET name=? WHERE id=?", (body.name, cid))


@app.delete("/api/courses/{cid}")
def delete_course(cid: str):
    with database() as db:
        files = rows(db, "SELECT id FROM files WHERE course=?", cid)
        db.execute("DELETE FROM courses WHERE id=?", (cid,))
    for f in files:
        shutil.rmtree(DATA / f["id"], ignore_errors=True)


@app.post("/api/courses/{cid}/files")
def upload(cid: str, file: UploadFile):
    name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    suffix = Path(name).suffix.lower()
    if suffix not in documents.FORMATS or len(name) > 240:
        raise HTTPException(
            400,
            "请选择 PDF、PPT、PPTX、DOC、DOCX、TXT 或 MD 文件，文件名不超过 240 字符。",
        )
    with database() as db:
        one(db, "SELECT id FROM courses WHERE id=?", cid)
    sid = uid()
    folder = DATA / sid
    folder.mkdir()
    path = folder / ("source" + suffix)
    saved = False
    try:
        with path.open("wb") as output:
            while content := file.file.read(2**20):
                if output.tell() + len(content) > documents.MAX_BYTES:
                    raise HTTPException(413, "单份文件不能超过 80 MB。")
                output.write(content)
        try:
            parsed = documents.extract(path)
        except documents.DocumentError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                422, "无法读取文件，请确认内容完整、格式正确且未加密。"
            ) from exc
        with database() as db:
            one(db, "SELECT id FROM courses WHERE id=?", cid)
            doc = add_file(db, cid, sid, name, parsed)
        saved = True
        return doc
    finally:
        if not saved:
            shutil.rmtree(folder, ignore_errors=True)


@app.delete("/api/files/{sid}")
def remove(sid: str):
    with database() as db:
        one(db, "SELECT id FROM files WHERE id=?", sid)
        db.execute("DELETE FROM files WHERE id=?", (sid,))
    shutil.rmtree(DATA / sid, ignore_errors=True)


@app.get("/api/files/{sid}")
def original(sid: str):
    with database() as db:
        name = one(db, "SELECT name FROM files WHERE id=?", sid)["name"]
    return FileResponse(
        DATA / sid / ("source" + Path(name).suffix.lower()),
        filename=name,
        media_type="application/octet-stream",
    )


@app.get("/api/files/{sid}/pages")
def metadata(sid: str):
    with database() as db:
        info = one(db, "SELECT mode FROM files WHERE id=?", sid)
        fields = "number,width,height" + (",text" if info["mode"] == "text" else "")
        return rows(
            db, f"SELECT {fields} FROM pages WHERE source=? ORDER BY number", sid
        )


@app.get("/api/files/{sid}/pages/{number}")
def picture(
    sid: str,
    number: int,
    q: str = Query(default="", max_length=100),
    width: int = Query(default=1320, ge=200, le=2400),
):
    with database() as db:
        one(db, "SELECT number FROM pages WHERE source=? AND number=?", sid, number)
    path = DATA / sid / "source.pdf"
    if not path.is_file():
        raise HTTPException(404, "页面不存在。")
    return Response(documents.render(path, number, q, width), media_type="image/png")


@app.get("/api/chats/{chat}")
def history(chat: str):
    with database() as db:
        items = rows(db, "SELECT * FROM turns WHERE chat=? ORDER BY rowid", chat)
        for item in items:
            item["refs"] = json.loads(item["refs"])
        return items


@app.delete("/api/chats/{chat}")
def delete_chat(chat: str):
    with database() as db:
        db.execute("DELETE FROM chats WHERE id=?", (chat,))


@app.post("/api/courses/{cid}/search")
def search(cid: str, scope: Scope):
    if not scope.query:
        raise HTTPException(400, "请输入要查找的关键词。")
    with database() as db:
        pages = selected(db, cid, scope)
    encoder = embedding
    if encoder.key and not scope.local:
        items = rag.hybrid(database, encoder, pages, scope.query, length=100)
        return {"count": len(items), "items": items, "semantic": True}
    return retrieve.search(pages, scope.query)


@app.post("/api/courses/{cid}/ask")
def ask(cid: str, scope: Question):
    model = connection
    with database() as db:
        previous = ""
        if scope.chat:
            one(db, "SELECT * FROM chats WHERE id=? AND course=?", scope.chat, cid)
            last = rows(
                db,
                "SELECT question FROM turns WHERE chat=? ORDER BY rowid DESC LIMIT 1",
                scope.chat,
            )
            previous = last[0]["question"] if last else ""
        pages = selected(db, cid, scope)
    encoder = embedding
    refs = (
        rag.hybrid(database, encoder, pages, scope.query, previous)
        if encoder.key and not scope.local
        else retrieve.rank(pages, scope.query, previous)
    )
    if model.key and refs and not scope.local:
        answer = models.ask(model, scope.query, refs, previous)
        mode = model.model
    else:
        if refs and any(
            term in refs[0]["snippet"][:24]
            for term in ["小结", "本章总结", "摘要", "内容提要"]
        ):
            refs = [
                r
                for r in refs
                if any(
                    term in r["snippet"][:24]
                    for term in ["小结", "本章总结", "摘要", "内容提要"]
                )
            ]
        answer = retrieve.extractive(refs)
        mode = "本地摘录"
        refs = refs[:3]
    for r in refs:
        r["snippet"] = retrieve.snippet(r["snippet"], r["focus"], 88)
        r["focus"] = r["focus"][:100]
    chat = scope.chat or uid()
    item = dict(
        id=uid(), chat=chat, question=scope.query, answer=answer, refs=refs, mode=mode
    )
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        one(db, "SELECT id FROM courses WHERE id=?", cid)
        if scope.chat:
            one(db, "SELECT * FROM chats WHERE id=? AND course=?", chat, cid)
            db.execute("UPDATE chats SET updated=? WHERE id=?", (time.time(), chat))
        else:
            db.execute(
                "INSERT INTO chats VALUES(?,?,?,?)",
                (chat, cid, scope.query[:32], time.time()),
            )
        db.execute(
            "INSERT INTO turns VALUES(?,?,?,?,?,?)",
            (item["id"], chat, scope.query, answer, json.dumps(refs), mode),
        )
    return item


@app.post("/api/courses/{cid}/map")
def mindmap(cid: str, scope: Scope):
    model = connection
    with database() as db:
        title = one(db, "SELECT name FROM courses WHERE id=?", cid)["name"]
        pages = selected(db, cid, scope)
    if not pages:
        raise HTTPException(422, "所选资料没有可提取的文字。")
    if model.key and not scope.local:
        encoder = embedding
        items = (
            (
                rag.hybrid(database, encoder, pages, scope.query)
                if encoder.key
                else retrieve.rank(pages, scope.query)
            )
            if scope.query
            else [retrieve.ref(p, "", 520) for p in retrieve.sample_pages(pages, 18)]
        )
        if not items:
            raise HTTPException(422, "未找到相关资料，请更换主题。")
        return models.outline(model, scope.query, title, [r["snippet"] for r in items])
    result = retrieve.local_map(pages, scope.query, title)
    if not result["branches"]:
        raise HTTPException(422, "未找到相关资料，请更换主题。")
    return result


@app.get("/api/model")
def settings():
    return connection.public() | {
        "office": bool(documents.office_bin()),
        "embedding": embedding.public(),
    }


@app.post("/api/model/test")
def test_model(form: models.Settings):
    current = connection if form.kind == "chat" else embedding
    candidate = current.update(form)
    names = candidate.discover()
    ticket = uid()
    now = time.monotonic()
    for token, record in list(tickets.items()):
        if record[0] < now:
            tickets.pop(token, None)
    tickets[ticket] = (
        now + 600,
        form.kind,
        candidate.base,
        hashlib.sha256(candidate.key.encode()).digest(),
        names,
    )
    return {"ticket": ticket, "models": names, "base": candidate.base}


@app.post("/api/model")
def save_model(form: models.Settings):
    global connection, embedding
    current = connection if form.kind == "chat" else embedding
    candidate = current.update(form)
    test = tickets.get(form.ticket)
    if (
        not test
        or test[0] < time.monotonic()
        or test[1:4]
        != (form.kind, candidate.base, hashlib.sha256(candidate.key.encode()).digest())
        or candidate.model not in test[4]
    ):
        raise HTTPException(400, "请先测试当前地址和密钥，并从返回的列表中选择模型。")
    if form.kind == "chat":
        candidate.complete([{"role": "user", "content": "请只回复 OK"}])
    else:
        candidate.embed(["课程检索", "学习资料"])
    if not tickets.pop(form.ticket, None):
        raise HTTPException(409, "设置已更改，请重新测试。")
    if form.kind == "chat":
        connection = candidate
    else:
        embedding = candidate
    return settings()


@app.delete("/api/model")
def forget(kind: str = "chat"):
    global connection, embedding
    if kind == "embedding":
        embedding = models.default()
    elif kind == "chat":
        connection = models.default()
    else:
        raise HTTPException(400, "模型类型无效")
    for token, record in list(tickets.items()):
        if record[1] == kind:
            tickets.pop(token, None)
    return settings()


if (ROOT / "dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "dist", html=True), name="web")
