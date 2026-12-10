# AWC の既出テーマ検索の試行

AWC0001〜AWC0200 を問題 ID で選び、`~/procon-statements` の AtCoder HTML から本文を読みます。既存テーマに範囲内の出典が複数ある場合、そのうち一問を検索に使い、残りのいずれかが何位に出るかを測ります。報告の件数はテーマと検索問題の組を単位とします。テーマが共通でも厳密な出題条件は異なる場合があります。

前処理結果はこのリポジトリの Git 管理外にある `.cache/dedup/atcoder/<問題ID>.embedding-input.json` に保存します。`text` はトークン化前の入力で、`sha256` はその UTF-8 バイト列のハッシュです。同じ出力は再実行時に書き換えません。ベクトルを生成せず前処理結果だけ更新するには、次のコマンドを実行します。

```sh
python3 tools/dedup/awc_pilot.py --prepare-only
```

Python 環境に `beautifulsoup4`、`numpy`、`onnxruntime`、`tokenizers` が必要です。[BGE-M3 ONNX int8](https://huggingface.co/gpahal/bge-m3-onnx-int8/tree/2b34e84) の `model_quantized.onnx` と `tokenizer.json` を同じローカルディレクトリに配置します。

```sh
python3 tools/dedup/awc_pilot.py \
  --model .cache/dedup/bge-m3-onnx-int8 \
  --report /tmp/rosetta-awc-pilot.json \
  --recommendations data/similar/atcoder.json
```

モデルと報告は Git 管理外に置きます。ベクトルは同じく Git 管理外の `.cache/dedup/atcoder/vectors.npz` に保存します。本文の SHA-256 が既存の行と一致すれば、そのベクトルを再利用します。モデル、トークナイザー、エンコード設定が変わると、現在のコーパスを再計算します。

報告には検索問題の ID、候補順位、新規計算と再利用の件数を出力します。実測時間にはキャッシュ照合と、必要な分のトークン化・ベクトル生成を含みます。サンプルを除いた本文を最大 2,048 トークンまで入力し、切り詰め件数も記録します。

`--recommendations` を指定すると、各問題の上位10件を問題 ID の索引として保存します。静的サイトはこの索引から最大5件を表示します。
