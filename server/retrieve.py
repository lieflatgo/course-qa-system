"""Page-level literal search and extractive Q&A over selected sources."""

from collections import Counter, defaultdict
import math
import re
import unicodedata

HAN = r"\u3400-\u9fff"
FILLERS = re.compile(
    r"请问|请|什么是|是什么|什么|为什么|怎么|怎样|如何|一下|哪些|介绍|简述|解释|能否|包括|关于|详细|一下|有哪些|说说|可以|根据|告诉我|给我|这个|它的|它|吗|的|了|是|和|与|有|在|呢|吗|啊|[？?，,。!！ ]+"
)


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold()


def compact(text):
    return "".join(normalize(text).split())


def occurrences(text, word):
    # Keep Chinese line-wrap matching, but don't match AI inside "obtain".
    if re.fullmatch("[a-z0-9]+", word):
        return len(
            re.findall(r"(?<![a-z0-9])" + word + r"(?![a-z0-9])", normalize(text))
        )
    return compact(text).count(word)


def readable(text):
    text = re.sub(r"[\u2e80-\u2fdf\uf900-\ufaff]", lambda m: normalize(m[0]), text)
    if "\n" in text:
        first, _, rest = text.partition("\n")
        if len(first.strip()) < 32:
            text = first + "　" + rest
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    if len(lines) > 2 and all(len(s) <= 18 for s in lines[1:]) and len(lines[0]) < 32:
        text = "　".join(lines)
    text = re.sub(r"\n\s*\n", "　", text)
    text = re.sub(r"(?<=[" + HAN + r"，、])[ \t\n]+(?=[" + HAN + r"，、。])", "", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text):
    for word in re.findall(r"[" + HAN + r"]+|[a-z0-9]+", text):
        if re.match("[a-z0-9]", word):
            yield word
        else:
            for i in range(len(word) - 1):
                yield word[i : i + 2]


def snippet(text, focus, length):
    if focus and length < 500:
        lines = text.splitlines(keepends=True)
        offset = 0
        for line in lines:
            if occurrences(line, compact(focus)) and len(line.strip()) >= 16:
                text = text[offset:]
                break
            offset += len(line)
    text = re.sub(r"答题区\s*_{5,}.*$", "", text, flags=re.S)
    txt = readable(text)
    q = r"\s*".join(map(re.escape, focus[:100]))
    match = re.search(q, txt, re.I) if q else None
    start = max(0, (match.start() if match else 0) - length // 4)
    start = min(max(0, len(txt) - length), start)
    return (
        ("…" if start else "")
        + txt[start : start + length]
        + ("…" if start + length < len(txt) else "")
    )


def ref(page, focus="", length=92):
    return {k: page[k] for k in ("source", "number", "name", "kind")} | {
        "snippet": snippet(page["text"], focus, length),
        "focus": focus,
        "heading": readable(page["text"].splitlines()[0])[:42]
        if page["text"].strip()
        else "",
    }


def search(pages, query):
    word = compact(query)
    results = []
    for p in pages:
        freq = occurrences(p["text"], word)
        if freq:
            results.append((freq, ref(p, query, max(len(query) + 18, 74))))
    results.sort(key=lambda r: -r[0])
    return {"count": len(results), "items": [r for _, r in results[:100]]}


def sample_pages(pages, count=8):
    by_file = defaultdict(list)
    for p in pages:
        by_file[p["source"]].append(p)
    picks = []
    for group in by_file.values():
        n = min(len(group), max(1, math.ceil(count / len(by_file))))
        picks.append([group[int(i * len(group) / n)] for i in range(n)])
    return [g[i] for i in range(count) for g in picks if i < len(g)][:count]


def rank(pages, query, previous=""):
    phrases = [p for p in FILLERS.split(normalize(query)) if len(p) >= 2]
    wanted = set(tokens(" ".join(phrases)))
    if previous and (
        not wanted or re.search(r"它|还有|上述|这个|再说|那|优缺点|适用场景", query)
    ):
        phrases += [p for p in FILLERS.split(normalize(previous)) if len(p) >= 2]
        wanted.update(tokens(" ".join(phrases)))
    if not pages:
        return []
    if re.search(
        r"(总结|概括|梳理|归纳).{0,8}(课程|课件|讲义|资料|全文|本章|文档)|主要讲了|课程大纲",
        query,
    ):
        summaries = [
            p
            for p in pages
            if re.search("小结|本章总结|摘要|内容提要|本节总结", p["text"][:45])
        ]
        candidates = summaries + sample_pages(pages)
        seen = set()
        selected = []
        for p in candidates:
            key = (p["source"], p["number"])
            if key not in seen and len(p["text"]) >= 30:
                seen.add(key)
                selected.append(p)
        return [ref(p, "", 1050) for p in (selected or candidates)[:8]]
    if not wanted:
        if re.search("总结|概括|主要|大纲|重点|梳理|综述", query):
            return [ref(p, "", 1050) for p in sample_pages(pages)]
        return [
            ref(p, query, 900) for p in pages if compact(query) in compact(p["text"])
        ][:8]

    # BM25 over Chinese bigrams and complete English words. Boost literal phrases.
    docs, df = [], Counter()
    for p in pages:
        body = compact(p["text"])
        counts = Counter(
            t for t in tokens(normalize(p["text"]).replace("\n", "")) if t in wanted
        )
        df.update(counts.keys())
        docs.append((p, body, counts))
    mean = sum(len(d[1]) for d in docs) / len(docs) or 1
    scores = []
    for p, body, counts in docs:
        matches = [w for w in phrases if w in body and occurrences(p["text"], w)]
        if not matches and (
            not counts or len(counts) < min(2, math.ceil(len(wanted) * 0.35))
        ):
            continue
        score = 0
        for t, n in counts.items():
            idf = math.log(1 + (len(pages) - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * n * 2.3 / (n + 1.3 * (0.4 + 0.6 * len(body) / mean))
        title = compact(p["text"].splitlines()[0])[:42]
        score += sum(len(w) * (2 if w in title else 1) for w in matches)
        coverage = len(counts) / max(1, len(wanted))
        score *= 0.25 + 0.75 * coverage
        if coverage > 0.7 and re.search(
            r"是什么|什么是|解释|定义|概念|怎么理解|如何理解", query
        ):
            for term in matches:
                if re.search(r"(什么是|理解|定义|认识)" + re.escape(term), title):
                    score += 15
                if re.search(
                    re.escape(term) + r"(是|指|可以理解为|被定义为|的定义)", body
                ):
                    score += 12
        if len(body) < 20 and not any(term in title for term in matches):
            score *= 0.4
        if "课堂讨论" in title and "讨论" not in query:
            score *= 0.55
        focus = (
            max(matches, key=lambda w: (len(w), -df[w]))
            if matches
            else min(counts, key=lambda t: (df[t], body.find(t)))
        )
        scores.append((score, p, focus))
    scores.sort(key=lambda row: -row[0])
    return [ref(p, w, 1050) for s, p, w in scores[:8] if s >= scores[0][0] * 0.42]


def extractive(refs):
    if not refs:
        return "在勾选的资料中没有找到足够的依据。试试课件中的关键词，或检查资料是否包含可提取的文字。"
    parts = []
    for i, item in enumerate(refs[:3], 1):
        excerpt = item["snippet"]
        if len(excerpt) > 300:
            excerpt = snippet(excerpt, item["focus"], 240)
        heading = item["heading"]
        if heading and len(heading) < 32 and excerpt.startswith(heading + " "):
            excerpt = heading + "\n\n" + excerpt[len(heading) :].lstrip()
        excerpt = re.sub(r"([\\*#>_\[\]~\x60])", r"\\\1", excerpt)
        excerpt = re.sub(r"\s*[•✓]\s*", "\n- ", excerpt).strip()
        if "\n" in excerpt:
            lead, rest = excerpt.split("\n", 1)
            if 2 <= len(lead) < 32:
                excerpt = f"**{lead}**\n\n{rest.strip()}"
        parts.append(f"{excerpt} [{i}]")
    return "\n\n".join(parts)


def local_map(pages, topic, title):
    def header_key(s):
        return re.sub(r"[\d\W_]+", "", normalize(s))

    headers = Counter(header_key(p["text"].splitlines()[0]) for p in pages)
    if topic:
        refs = rank(pages, topic)
        selected = {(r["source"], r["number"]): i for i, r in enumerate(refs)}
        pages = sorted(
            (p for p in pages if (p["source"], p["number"]) in selected),
            key=lambda p: selected[p["source"], p["number"]],
        )
    groups = defaultdict(list)
    for p in pages:
        groups[p["name"]].append(p)
    branches = []

    def short(text, n=10):
        text = re.sub(r"^(\d+\.)*\d+(\s+|\.)", "", text.strip())
        return re.split(r"[:：，。；（(]", text)[0][:n].strip() or text[:n]

    def headings(page):
        lines = [s.strip(" •✓-#·") for s in page["text"].splitlines()]
        if lines and headers[header_key(lines[0])] >= 3 and len(lines) > 1:
            lines = lines[1:]
        return [
            s
            for s in lines
            if len(s) > 1
            and not s.isdigit()
            and s.count("_") < 3
            and "课程讲义" not in s
            and "答题区" not in s
            and not s.startswith("/")
        ]

    def representative(group, n):
        if topic:
            return group[:n]
        result = []
        n = min(n, len(group))
        for i in range(n):
            candidates = group[i * len(group) // n : (i + 1) * len(group) // n]

            def score(p):
                lines = headings(p)
                heading = lines[0] if lines else ""
                return (
                    (2 if 3 <= len(heading) <= 15 else 0)
                    + min(4, p["text"].count("："))
                    + int(len(p["text"]) > 60)
                    - (5 if re.search("课堂讨论|QQ群|案例|练习题|例子", heading) else 0)
                )

            result.append(max(candidates, key=score))
        return result

    if len(groups) == 1:
        sample = representative(pages, 5)
        for p in sample:
            lines = headings(p) or [p["name"].rsplit(".", 1)[0]]
            terms = [s for s in lines[1:] if re.match(r"^.{2,10}[:：]", s)]
            if not terms:
                terms = [
                    s
                    for s in lines[1:]
                    if 2 <= len(s) <= 12 and not re.search("[，。•、]", s)
                ]
            leafs = list(dict.fromkeys(short(s) for s in terms))[:3]
            branches.append({"label": lines[0][:15], "children": leafs})
    else:
        for name, group in list(groups.items())[:6]:
            children = []
            for p in representative(group, 3):
                first = short(next(iter(headings(p)), ""))
                if first and first not in children:
                    children.append(first)
            branches.append(
                {"label": name.rsplit(".", 1)[0][:16], "children": children}
            )
    return {"root": (topic or title)[:18], "branches": branches}
