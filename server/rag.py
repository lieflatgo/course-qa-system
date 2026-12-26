"""On-demand page chunks with a local, model-specific SQLite vector cache."""

from array import array
import hashlib
import math
from threading import Lock
from fastapi import HTTPException
from . import retrieve

index_lock = Lock()


def chunks(pages):
    for page in pages:
        text = page["text"]
        for i in range(0, len(text), 540):
            part = text[i : i + 620].strip()
            if part:
                yield page | {"text": part, "part": i}
            if i + 620 >= len(text):
                break


def key(p):
    return p["source"], p["number"], p["part"]


def indexed(database, model, parts, dimension):
    space = hashlib.sha256(
        f"v1:{model.base}:{model.model}:{dimension}".encode()
    ).hexdigest()
    with index_lock:
        cache = {}
        with database() as db:
            for sid in {p["source"] for p in parts}:
                for n, i, blob in db.execute(
                    "SELECT number,part,vector FROM vectors WHERE space=? AND source=?",
                    (space, sid),
                ):
                    cache[sid, n, i] = array("f", blob)
        missing = [p for p in parts if key(p) not in cache]
        for start in range(0, len(missing), 16):
            batch = missing[start : start + 16]
            data = model.embed([p["text"] for p in batch])
            if any(len(v) != dimension for v in data):
                raise HTTPException(
                    502, "向量维度发生变化，请重新测试 Embedding 模型。"
                )
            with database() as db:
                db.execute("BEGIN IMMEDIATE")
                for p, vec in zip(batch, data, strict=True):
                    k = key(p)
                    if not db.execute(
                        "SELECT 1 FROM files WHERE id=?", (k[0],)
                    ).fetchone():
                        raise HTTPException(409, "资料已删除，请刷新。")
                    cache[k] = array("f", vec)
                    db.execute(
                        "INSERT OR REPLACE INTO vectors VALUES(?,?,?,?,?)",
                        (space, *k, cache[k].tobytes()),
                    )
        return cache


def hybrid(database, model, pages, query, previous="", length=1050):
    if not pages:
        return []
    parts = list(chunks(pages))
    context = (
        previous[-150:] + " " + query
        if previous
        and len(query) < 12
        and any(w in query for w in ("它", "这个", "上述", "还有", "那"))
        else query
    )
    vector = model.embed([context[:620]])[0]
    cache = indexed(database, model, parts, len(vector))
    ranks = {
        (r["source"], r["number"]): i
        for i, r in enumerate(retrieve.rank(pages, query, previous))
    }
    best = {}
    for part in parts:
        pair = key(part)[:2]
        similarity = math.fsum(
            x * y for x, y in zip(vector, cache[key(part)], strict=True)
        )
        exact = retrieve.occurrences(part["text"], retrieve.compact(query)) > 0
        rank = ranks.get(pair)
        score = (
            similarity
            + (0.16 if exact else 0)
            + (0.085 / (1 + rank) if rank is not None else 0)
        )
        if pair not in best or best[pair][0] < score:
            best[pair] = (score, part, exact, similarity)
    ordered = sorted(best.values(), key=lambda row: -row[0])
    refs = []
    for score, p, exact, sim in ordered:
        if not exact and (score < ordered[0][0] - 0.16 or sim < 0.25):
            continue
        r = retrieve.ref(p, query[:100] if exact else "", length)
        r["match"] = "原文匹配" if exact else "语义相关"
        refs.append(r)
        if len(refs) == 8:
            break
    return refs
