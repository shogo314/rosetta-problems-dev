# AtCoder・AOJ・Library Checker の類題索引

AWC0001〜AWC0221 と、本文がキャッシュにある登録済みの PAST を問題 ID で選び、`~/procon-statements` の AtCoder HTML から本文を読みます。Library Checker は同じキャッシュにある公式リポジトリの `categories.toml` に載っている問題を対象とし、`task.md` と `info.toml` から本文と制約を取り出します。AOJ は登録済みで問題文キャッシュがある問題を対象とし、JSON の HTML から入出力例を除いた本文を取り出します。DOJ はキャッシュに本文のある登録済み問題を対象とし、数式は KaTeX の TeX 注釈を使います。すべての対象を同じ索引で検索します。

既存テーマに範囲内の出典が複数ある場合、そのうち一問を検索に使い、残りのいずれかが何位に出るかを測ります。報告の件数はテーマと検索問題の組を単位とします。テーマが共通でも厳密な出題条件は異なる場合があります。

前処理結果はこのリポジトリの Git 管理外にある `.cache/dedup/<ジャッジ>/<問題ID>.embedding-input.json` に保存します。`text` はトークン化前の入力で、`sha256` はその UTF-8 バイト列のハッシュです。同じ出力は再実行時に書き換えません。ベクトルを生成せず前処理結果だけ更新するには、次のコマンドを実行します。

```sh
python3 tools/dedup/awc_pilot.py --prepare-only
```

Python 環境に `beautifulsoup4`、`numpy`、`onnxruntime`、`tokenizers` が必要です。[BGE-M3 ONNX int8](https://huggingface.co/gpahal/bge-m3-onnx-int8/tree/2b34e84) の `model_quantized.onnx` と `tokenizer.json` を同じローカルディレクトリに配置します。

```sh
python3 tools/dedup/awc_pilot.py \
  --model .cache/dedup/bge-m3-onnx-int8 \
  --report /tmp/rosetta-awc-pilot.json \
  --recommendations data/similar/problems.json
```

モデルと報告は Git 管理外に置きます。ベクトルは同じく Git 管理外の `.cache/dedup/vectors.npz` に保存します。本文の SHA-256 が既存の行と一致すれば、そのベクトルを再利用します。2,048 トークンから 4,096 トークンへの移行時は、同じモデルとトークナイザーで全文を処理できていた行を再利用し、切り詰められていた問題を再計算します。

報告には検索問題の ID、候補順位、新規計算と再利用の件数を出力します。実測時間にはキャッシュ照合と、必要な分のトークン化・ベクトル生成を含みます。サンプルを除いた本文を最大 4,096 トークンまで入力し、切り詰め件数も記録します。

`--recommendations` を指定すると、各問題の上位10件を問題 ID の索引として保存します。静的サイトはこの索引から最大5件を表示します。

## ABC の本文と索引を更新する

`~/procon-statements/atcoder/list/` に AtCoder Problems の `contest-problem.json` を日付付きで保存します。ABC の回に含まれる問題 ID を採用するので、ARC と同時出題された問題も一度だけ登録します。

```sh
mkdir -p .cache/dedup
python3 tools/dedup/abc_catalog.py --missing .cache/dedup/abc-missing.tsv
python3 -I ~/procon-statements/tools/fetch.py atcoder html 5 --input-file .cache/dedup/abc-missing.tsv
```

取得後に `abc_catalog.py` を再実行して登録一覧に追加し、上記の索引生成コマンドを実行します。取得途中でも、その時点で本文のある問題を索引に反映できます。

SamCoding は共有キャッシュの `samcoding/list/*-sitemap.xml` の最新スナップショットに載る問題を対象とします。英語版の `*.en.html` があれば優先し、入出力例の前までを使います。新しい問題を対象にする際はジャッジ一覧にも登録します。

ShareOJ は登録済みで本文キャッシュのある問題を対象とします。入出力例より前の本文を使い、数式は KaTeX の TeX 注釈を取り出します。

## 簡略文の生成

ローカルの llama.cpp サーバーを起動し、同じモデルファイルを指定して類題索引の全問題を処理します。

```sh
llama-server -m .cache/dedup/llm/qwen3-4b.gguf \
  --host 127.0.0.1 --port 18081 -c 16384 -np 2 -t 8 -ngl 0
python3 tools/dedup/simplify.py --model .cache/dedup/llm/qwen3-4b.gguf
```

生成結果は Git 管理外の `.cache/dedup/simplified/<ジャッジ>/<問題ID>.json` に保存します。元の前処理済み本文、モデル、指示文の SHA-256 が一致する行を再利用するので、中断後も同じコマンドで再開できます。少数で試す場合は `--problem atcoder/awc0073_a` などを指定できます。

## 問題ページの概要と類題索引を更新する

サイトで使う概要の正本は `data/similar/overviews.json` です。掲載内容を修正するときはこのファイルを編集します。次のコマンドで概要を BGE-M3 でベクトル化し、類題上位10件を `data/similar/problems.json` に保存します。

```sh
PYTHONPATH=.cache/dedup/python-deps python3.13 tools/dedup/publish_overviews.py \
  --model .cache/dedup/bge-m3-onnx-int8
```

類題索引に追加した問題の概要を取り込むには、`--drafts .cache/dedup/simplified-drafts/qwen3-8b-v6` のように生成結果の場所を指定します。まだ概要がない問題について、生成時の本文ハッシュと前処理済み本文の SHA-256 が合うことを確認します。

概要のベクトルは `.cache/dedup/overview-vectors.npz` に保存します。概要の本文が変わった問題だけを再ベクトル化し、類題の順位は全件で計算し直します。同じエンコーダーで生成済みのベクトルが別ファイルにある場合は `--seed-vectors` で取り込めます。サイトのビルドには Git で管理する2つの JSON を使います。
