"""Measure local embedding retrieval on the first 200 AtCoder Weekday Contests."""

import argparse
import hashlib
import json
import re
import tempfile
import time
from collections import Counter
from pathlib import Path
from zipfile import BadZipFile

import numpy as np
from bs4 import BeautifulSoup

REPO = Path(__file__).resolve().parents[2]
PREPARED_DIR = REPO / ".cache/dedup/atcoder"
VECTOR_CACHE = PREPARED_DIR / "vectors.npz"
AWC_ID = re.compile(r"awc(?:00(?:0[1-9]|[1-9][0-9])|01[0-9]{2}|0200)_[a-z0-9]+")
MAX_TOKENS = 2048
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


def read_corpus(cache, *, save_prepared=False):
    metadata = json.loads((REPO / "data/judge/atcoder/problem.json").read_text())
    ids = sorted(row["id"] for row in metadata if AWC_ID.fullmatch(row["id"]))
    pages = {
        page.stem: page
        for page in sorted((cache / "atcoder/problems").rglob("*.html"))
        if AWC_ID.fullmatch(page.stem)
    }
    if save_prepared:
        PREPARED_DIR.mkdir(parents=True, exist_ok=True)
    texts = []
    for problem in ids:
        if problem not in pages:
            raise ValueError(f"問題文キャッシュがありません: {problem}")
        page = pages[problem]
        soup = BeautifulSoup(page.read_text(), "html.parser")
        statement = soup.select_one("#task-statement .lang-ja") or soup.select_one(
            "#task-statement"
        )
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
        if not text:
            raise ValueError(f"問題文が空です: {problem}")
        if save_prepared:
            save_embedding_input(PREPARED_DIR / f"{problem}.embedding-input.json", text)
        texts.append(text)
    return ids, texts


def read_themes(ids):
    groups = {}
    corpus = set(ids)
    for path in sorted((REPO / "data/problem").glob("*.json")):
        theme = json.loads(path.read_text())
        problems = {
            source["problem"] for source in theme["sources"]
            if source["judge"] == "atcoder" and source["problem"] in corpus
        }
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


def encoder_key(model):
    files = ("model_quantized.onnx", "tokenizer.json")
    digests = []
    for filename in files:
        with (model / filename).open("rb") as file:
            digests.append(hashlib.file_digest(file, "sha256").hexdigest())
    settings = [ENCODER_VERSION, MAX_TOKENS, BATCH_SIZE, *digests]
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
    key = encoder_key(model)
    hashes = [text_digest(text) for text in texts]
    cached = load_vectors(path, key)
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
    if missing:
        save_vectors(path, key, hashes, vectors, truncated)
    return vectors, int(truncated.sum()), len(missing)


def evaluate(ids, groups, vectors):
    similarities = vectors @ vectors.T
    np.fill_diagonal(similarities, -np.inf)
    ranks = {}
    neighbors = {}
    for row, indices in zip(ids, np.argsort(-similarities, axis=1, kind="stable")):
        ranked_ids = [ids[i] for i in indices[:-1]]
        neighbors[row] = ranked_ids[:20]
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
