"""Generate similar problems from cached competitive programming statements."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import time
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import BadZipFile

import numpy as np
from bs4 import BeautifulSoup
from bs4.element import NavigableString, Tag
if __package__:
    from .abc_catalog import abc_pairs
else:
    from abc_catalog import abc_pairs

REPO = Path(__file__).resolve().parents[2]
PREPARED_DIR = REPO / ".cache/dedup"
VECTOR_CACHE = PREPARED_DIR / "vectors.npz"
AWC_ID = re.compile(r"awc(?:00(?:0[1-9]|[1-9][0-9])|01[0-9]{2}|02(?:[01][0-9]|2[01]))_[a-z0-9]+")
PAST_ID = re.compile(r"past[0-9]+_[a-z0-9]+")
MAX_TOKENS = 4096
PREVIOUS_MAX_TOKENS = 2048
BATCH_SIZE = 8
# Increment when the tokenization or dense vector normalization changes.
ENCODER_VERSION = 1


def text_digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def save_embedding_input(path, text):
    data = json.dumps(
        {"sha256": text_digest(text), "text": text},
        ensure_ascii=False,
        indent=2,
    ) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == data:
        return
    with tempfile.NamedTemporaryFile(
        dir=path.parent, encoding="utf-8", mode="w", delete=False,
    ) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def read_atcoder(cache):
    metadata = json.loads((REPO / "data/judge/atcoder/problem.json").read_text())
    abc = abc_pairs(cache)
    registered = {row["id"] for row in metadata}
    pages = {
        page.stem: page
        for page in sorted((cache / "atcoder/problems").rglob("*.html"))
        if page.stem in registered and (
            page.stem in abc or AWC_ID.fullmatch(page.stem) or PAST_ID.fullmatch(page.stem)
        )
    }
    ids = sorted(pages.keys() | {key for key in registered if AWC_ID.fullmatch(key)})
    available = {}
    for problem in ids:
        if problem not in pages:
            raise ValueError(f"問題文キャッシュがありません: {problem}")
        page = pages[problem]
        soup = BeautifulSoup(page.read_text(), "html.parser")
        statement = soup.select_one("#task-statement .lang-ja") or soup.select_one(
            "#task-statement"
        )
        if statement is None and problem in abc and not AWC_ID.fullmatch(problem):
            continue
        if statement is None:
            raise ValueError(f"問題文を抽出できません: {problem}")
        # Keep the statement and conditions. Sample values can dominate similarities.
        sections = []
        for section in statement.select("section"):
            heading = section.find("h3")
            if heading and heading.get_text(strip=True).startswith(("入力例", "出力例", "Sample")):
                continue
            sections.append(section.get_text(" ", strip=True))
        text = "\n".join(sections)
        if not text and problem in abc and not AWC_ID.fullmatch(problem):
            continue
        if not text:
            raise ValueError(f"問題文が空です: {problem}")
        available[problem] = text
    return list(available), list(available.values())


def read_aoj(cache):
    registered = {
        row["id"] for row in json.loads((REPO / "data/judge/aoj/problem.json").read_text())
    }
    corpus = {}
    for page in sorted((cache / "aoj/problems").glob("*.json")):
        if page.stem not in registered:
            continue
        html = json.loads(page.read_text())["html"]
        soup = BeautifulSoup(html, "html.parser")
        parts = []
        sample = False
        for node in soup.descendants:
            if isinstance(node, Tag) and re.fullmatch(r"h[1-6]", node.name):
                heading = node.get_text(" ", strip=True).casefold()
                sample = "sample" in heading or heading.startswith(("入力例", "出力例", "入出力例", "サンプル"))
            elif type(node) is NavigableString and not sample and node.strip():
                parts.append(node.strip())
        if not parts:
            raise ValueError(f"問題文を抽出できません: aoj/{page.stem}")
        corpus[page.stem] = " ".join(parts)
    return list(corpus), list(corpus.values())


def restore_tex(section):
    for math in section.select(".katex"):
        annotation = math.find("annotation")
        if annotation is not None:
            math.replace_with(f"${annotation.get_text()}$")


def read_doj(cache):
    registered = {
        row["id"] for row in json.loads((REPO / "data/judge/doj/problem.json").read_text())
    }
    corpus = {}
    for page in sorted((cache / "doj/problems").glob("*.html")):
        if page.stem not in registered:
            continue
        soup = BeautifulSoup(page.read_text(), "html.parser")
        heading = soup.select_one(".problem-statement-heading-row")
        if heading is None:
            continue
        statement = heading.parent.select_one(".problem-rich-text")
        if statement is None:
            continue
        plain = statement.get_text(" ", strip=True)
        if not plain or ("ATTACHMENTS" in plain and "다운로드" in plain):
            continue
        sections = [statement]
        for row in heading.parent.parent.select(".problem-section-heading-row"):
            label = row.find("h2").get_text(strip=True)
            if label in {"입력", "출력", "제한", "Input", "Output", "Constraints"}:
                if body := row.parent.select_one(".problem-rich-text"):
                    sections.append(body)
        parts = []
        for section in sections:
            restore_tex(section)
            parts.append(section.get_text(" ", strip=True))
        corpus[page.stem] = "\n".join(parts)
    return list(corpus), list(corpus.values())


def read_shareoj(cache):
    registered = {
        row["id"] for row in json.loads((REPO / "data/judge/share-oj/problem.json").read_text())
    }
    corpus = {}
    for page in sorted((cache / "shareoj/problems").glob("*.html")):
        if page.stem not in registered:
            continue
        soup = BeautifulSoup(page.read_text(), "html.parser")
        statement = soup.select_one(".markdown-body")
        if statement is None:
            raise ValueError(f"問題文を抽出できません: share-oj/{page.stem}")
        restore_tex(statement)
        parts = []
        for element in statement.find_all(recursive=False):
            text = element.get_text(" ", strip=True)
            if element.name in {"h2", "h3"} and text.startswith(("サンプル", "入出力例", "入力例", "出力例", "Sample", "Example")):
                break
            if text:
                parts.append(text)
        if not parts:
            raise ValueError(f"問題文が空です: share-oj/{page.stem}")
        corpus[page.stem] = "\n".join(parts)
    return list(corpus), list(corpus.values())


def samcoding_paths(cache):
    root = cache / "samcoding"
    snapshot = max((root / "list").glob("*-sitemap.xml"))
    for loc in ET.parse(snapshot).findall(".//{*}loc"):
        match = re.fullmatch(r"https://samcoding\.uz/problems/(\d+)/([A-Za-z0-9]+)/?", loc.text)
        if match:
            contest, index = match.groups()
            yield f"{contest}_{index}", root / "problems" / contest / f"{index}.html"


def read_samcoding(cache):
    registered = {
        row["id"] for row in json.loads((REPO / "data/judge/samcoding/problem.json").read_text())
    }
    corpus = {}
    for problem, path in samcoding_paths(cache):
        if problem not in registered:
            raise ValueError(f"SamCoding の登録がありません: {problem}")
        english = path.with_suffix(".en.html")
        page = english if english.is_file() else path
        soup = BeautifulSoup(page.read_text(), "html.parser")
        heading = soup.select_one(".post-text.description h3")
        if heading is None:
            raise ValueError(f"問題文を抽出できません: samcoding/{problem}")
        parts = []
        for element in heading.next_siblings:
            if not isinstance(element, Tag):
                continue
            text = element.get_text(" ", strip=True)
            if (element.name == "h4" and text.casefold().startswith(("misol", "example", "sample"))) or (
                "table-responsive" in element.get("class", [])
            ):
                break
            if text and not text.startswith(("Vaqt limiti:", "Time limit:")):
                parts.append(text)
        if not parts:
            raise ValueError(f"問題文を抽出できません: samcoding/{problem}")
        corpus[problem] = "\n".join(parts)
    ids = sorted(corpus)
    return ids, [corpus[problem] for problem in ids]


def read_yosupo(cache):
    repo = cache / "yosupo/library-checker-problems"
    categories = tomllib.loads(subprocess.check_output(
        ["git", "-C", str(repo), "show", "HEAD:categories.toml"], text=True,
    ))["categories"]
    ids = sorted({problem for category in categories for problem in category["problems"]})
    registered = {
        row["id"] for row in json.loads((REPO / "data/judge/yosupo/problem.json").read_text())
    }
    if missing := set(ids) - registered:
        raise ValueError(f"Library Checker の登録がありません: {', '.join(sorted(missing))}")
    tasks = {path.parent.name: path for path in repo.glob("*/*/task.md")}
    headings = {"statement": "問題文", "constraints": "制約", "input": "入力", "output": "出力"}
    texts = []
    for problem in ids:
        task = tasks[problem]
        params = tomllib.loads(task.with_name("info.toml").read_text()).get("params", {})
        sections = re.split(r"(?m)^##\s+@\{keyword\.(\w+)\}[ \t]*$", task.read_text())
        parts = []
        for section, body in zip(sections[1::2], sections[2::2], strict=True):
            if section not in headings:
                continue
            body = re.sub(r"@\{example\.[^}]+\}", "", body)
            body = re.sub(
                r"@\{lang\.(?:ja|en)\}.*?@\{lang\.end\}",
                japanese_or_english, body, flags=re.S,
            )
            body = re.sub(r"@\{param\.(\w+)\}", lambda m: str(params.get(m[1], m[1])), body)
            body = re.sub(r"@\{keyword\.(\w+)\}", lambda m: headings.get(m[1], m[1]), body)
            parts.append(f"{headings[section]} {body.strip()}")
        if not parts:
            raise ValueError(f"問題文を抽出できません: yosupo/{problem}")
        texts.append("\n".join(parts))
    return ids, texts


def japanese_or_english(match):
    variants = re.split(r"@\{lang\.(ja|en|end)\}", match[0])
    languages = dict(zip(variants[1::2], variants[2::2], strict=True))
    return languages.get("ja", "").strip() or languages.get("en", "").strip()


def read_corpus(cache, *, save_prepared=False):
    corpus = {}
    for judge, read in (
        ("atcoder", read_atcoder), ("aoj", read_aoj), ("doj", read_doj),
        ("samcoding", read_samcoding), ("share-oj", read_shareoj), ("yosupo", read_yosupo),
    ):
        ids, texts = read(cache)
        if save_prepared:
            directory = PREPARED_DIR / judge
            directory.mkdir(parents=True, exist_ok=True)
            for problem, text in zip(ids, texts, strict=True):
                save_embedding_input(directory / f"{problem}.embedding-input.json", text)
        corpus.update((f"{judge}/{problem}", text) for problem, text in zip(ids, texts, strict=True))
    return list(corpus), list(corpus.values())


def read_themes(ids):
    groups = {}
    corpus = set(ids)
    for path in sorted((REPO / "data/problem").glob("*.json")):
        theme = json.loads(path.read_text())
        problems = {
            f"{source.get('judge')}/{source.get('problem')}" for source in theme["sources"]
        } & corpus
        if len(problems) >= 2:
            groups[theme["id"]] = problems
    return groups


def encode(texts, model, threads):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    session = ort.InferenceSession(
        model / "model_quantized.onnx", sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    tokenizer = Tokenizer.from_file(str(model / "tokenizer.json"))
    names = [item.name for item in session.get_inputs()]
    dense = session.get_outputs()[0].name

    def infer(encoded):
        inputs = {
            "input_ids": np.asarray([item.ids for item in encoded], dtype=np.int64),
            "attention_mask": np.asarray(
                [item.attention_mask for item in encoded], dtype=np.int64
            ),
            "token_type_ids": np.asarray([item.type_ids for item in encoded], dtype=np.int64),
        }
        return session.run([dense], {name: inputs[name] for name in names})[0]

    lengths = np.array([len(item.ids) for item in tokenizer.encode_batch(texts)])
    tokenizer.enable_truncation(max_length=MAX_TOKENS)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    order = sorted(range(len(texts)), key=lengths.__getitem__)
    batches = []
    for start in range(0, len(order), BATCH_SIZE):
        batch = [texts[i] for i in order[start:start + BATCH_SIZE]]
        batches.append(infer(tokenizer.encode_batch(batch)))
    embeddings = np.concatenate(batches)[np.argsort(order)]
    embeddings /= np.linalg.norm(embeddings, axis=1, keepdims=True)
    return embeddings, lengths > MAX_TOKENS


def encoder_key(model, max_tokens):
    files = ("model_quantized.onnx", "tokenizer.json")
    digests = []
    for filename in files:
        with (model / filename).open("rb") as file:
            digests.append(hashlib.file_digest(file, "sha256").hexdigest())
    settings = [ENCODER_VERSION, max_tokens, BATCH_SIZE, *digests]
    return text_digest(json.dumps(settings))


def load_vectors(path, key):
    try:
        with np.load(path, allow_pickle=False) as data:
            if data["encoder"].item() == key:
                return {
                    digest: (vector, truncated)
                    for digest, vector, truncated in zip(
                        data["hashes"].tolist(), data["vectors"], data["truncated"], strict=True
                    )
                }
    except (OSError, EOFError, ValueError, KeyError, BadZipFile):
        # The cache can be rebuilt from the problem statements.
        pass
    return {}


def save_vectors(path, key, hashes, vectors, truncated):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            np.savez(temporary, encoder=key, hashes=hashes, vectors=vectors, truncated=truncated)
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def encode_cached(texts, model, threads, path):
    key = encoder_key(model, MAX_TOKENS)
    hashes = [text_digest(text) for text in texts]
    cache_source = path if path.is_file() else path.parent / "atcoder/vectors.npz"
    cached = load_vectors(cache_source, key)
    migrated = False
    if not cached and cache_source.is_file():
        previous = load_vectors(cache_source, encoder_key(model, PREVIOUS_MAX_TOKENS))
        # Raising the limit leaves the token sequence of untruncated inputs intact.
        cached = {digest: row for digest, row in previous.items() if not row[1]}
        migrated = bool(cached)
    missing = {
        digest: text for digest, text in zip(hashes, texts, strict=True)
        if digest not in cached
    }
    if missing:
        vectors, truncated = encode(list(missing.values()), model, threads)
        for digest, vector, flag in zip(missing, vectors, truncated, strict=True):
            cached[digest] = (vector, flag)
    rows = [cached[digest] for digest in hashes]
    vectors = np.stack([vector for vector, _ in rows])
    truncated = np.array([flag for _, flag in rows], dtype=bool)
    if missing or migrated or cache_source != path:
        save_vectors(path, key, hashes, vectors, truncated)
    return vectors, int(truncated.sum()), len(missing)


def evaluate(ids, groups, vectors):
    similarities = vectors @ vectors.T
    np.fill_diagonal(similarities, -np.inf)
    queries_with_theme = set().union(*groups.values())
    ranks = {}
    neighbors = {}
    for row, indices in zip(ids, np.argsort(-similarities, axis=1, kind="stable")):
        ranked_ids = [ids[i] for i in indices[:-1]]
        neighbors[row] = ranked_ids[:20]
        if row in queries_with_theme:
            ranks[row] = {candidate: rank for rank, candidate in enumerate(ranked_ids, 1)}
    queries = []
    for theme, problems in groups.items():
        for query in sorted(problems):
            match = min(problems - {query}, key=ranks[query].__getitem__)
            queries.append({
                "theme": theme, "query": query, "first_match": match,
                "rank": ranks[query][match], "top_20": neighbors[query],
            })
    return queries, neighbors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / "procon-statements")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--prepare-only", action="store_true", help="前処理結果のみ保存")
    parser.add_argument("--recommendations", type=Path)
    parser.add_argument("--threads", default=8, type=int)
    args = parser.parse_args()

    if args.prepare_only:
        if args.recommendations is not None or args.report is not None:
            parser.error("--prepare-only は --recommendations や --report と併用できません")
    elif args.model is None or args.report is None:
        parser.error("ベクトル生成には --model と --report が必要です")

    ids, texts = read_corpus(args.cache, save_prepared=True)
    if args.prepare_only:
        print(f"{len(ids)} 問の前処理結果を保存しました")
        return
    groups = read_themes(ids)
    print(f"{len(ids)} 問、複数出典のある {len(groups)} テーマ", flush=True)
    started = time.perf_counter()
    vectors, truncated, encoded = encode_cached(texts, args.model, args.threads, VECTOR_CACHE)
    seconds = time.perf_counter() - started
    queries, neighbors = evaluate(ids, groups, vectors)
    report = {
        "problems": len(ids), "themes": len(groups), "queries": len(queries),
        "seconds": seconds, "problems_per_second": encoded / seconds,
        "encoded": encoded, "reused": len(ids) - encoded,
        "truncated": truncated, "max_tokens": MAX_TOKENS, "threads": args.threads,
        "hits": {k: sum(row["rank"] <= k for row in queries) for k in (1, 5, 10, 20)},
        "first_match_ranks": dict(sorted(Counter(row["rank"] for row in queries).items())),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    args.report.write_text(
        json.dumps({**report, "results": queries}, ensure_ascii=False, indent=2) + "\n"
    )
    if args.recommendations is not None:
        # Keep one row per problem so changes to the public index are easy to review.
        entries = [
            f"  {json.dumps(problem)}: {json.dumps(candidates[:10])}"
            for problem, candidates in neighbors.items()
        ]
        args.recommendations.write_text("{\n" + ",\n".join(entries) + "\n}\n")


if __name__ == "__main__":
    main()
