"""Export problem overviews and build the site's overview-based similarity index."""

import argparse
import json
from pathlib import Path

import numpy as np

from awc_pilot import (
    MAX_TOKENS, PREPARED_DIR, REPO, encode_cached, encoder_key, evaluate,
    load_vectors, save_vectors, text_digest,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drafts", type=Path, help="概要が未登録の問題に使う生成結果")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--seed-vectors", type=Path, nargs="*", default=[])
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()

    index_path = REPO / "data/similar/problems.json"
    overview_path = REPO / "data/similar/overviews.json"
    ids = sorted(json.loads(index_path.read_text()))
    existing = json.loads(overview_path.read_text()) if overview_path.exists() else {}
    overviews = {}
    for key in ids:
        if key in existing:
            text = existing[key]
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"登録済みの概要が空か、文字列ではありません: {key}")
            overviews[key] = text
            continue
        if args.drafts is None:
            parser.error(f"未登録の概要を取り込むには --drafts が必要です: {key}")
        source = json.loads((PREPARED_DIR / f"{key}.embedding-input.json").read_text())
        draft = json.loads((args.drafts / f"{key}.json").read_text())
        text = draft["text"].strip()
        if not text or draft["source_sha256"] != source["sha256"]:
            raise ValueError(f"概要が空か、前処理済み本文と一致しません: {key}")
        overviews[key] = text

    texts = list(overviews.values())
    vector_path = PREPARED_DIR / "overview-vectors.npz"
    if args.seed_vectors:
        encoder = encoder_key(args.model, MAX_TOKENS)
        cached = load_vectors(vector_path, encoder)
        for path in args.seed_vectors:
            cached.update(load_vectors(path, encoder))
        matching = {digest: cached[digest] for digest in map(text_digest, texts) if digest in cached}
        if matching:
            vectors, flags = zip(*matching.values(), strict=True)
            save_vectors(vector_path, encoder, list(matching), np.stack(vectors), flags)

    vectors, truncated, encoded = encode_cached(texts, args.model, args.threads, vector_path)
    _, neighbors = evaluate(ids, {}, vectors)
    overview_rows = [f"  {json.dumps(key)}: {json.dumps(text, ensure_ascii=False)}"
                     for key, text in overviews.items()]
    index_rows = [f"  {json.dumps(key)}: {json.dumps(candidates[:10])}"
                  for key, candidates in neighbors.items()]
    if overviews != existing or not overview_path.exists():
        overview_path.write_text("{\n" + ",\n".join(overview_rows) + "\n}\n")
    index_path.write_text("{\n" + ",\n".join(index_rows) + "\n}\n")
    print(f"{len(ids)} 問、既存ベクトル再利用 {len(ids) - encoded} 問、新規入力 {encoded} 件、切り詰め {truncated} 件")


if __name__ == "__main__":
    main()
