import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "「似た問題」の選び方 | Rosetta Problems",
  description: "競技プログラミングの問題文をベクトル化し、コサイン類似度で候補を選ぶ方法を説明します。",
};

const heading = "text-xl font-semibold";
const link = "text-blue-600 underline";

export default function SimilarityPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-8 leading-relaxed">
      <header className="space-y-3">
        <h1 className="text-2xl font-bold">「似た問題」の選び方</h1>
        <p>
          問題文を BGE-M3 でベクトル化し、文章の内容が近い候補を問題ページに最大5件表示します。
          現在の比較対象は AtCoder Weekday Contest の AWC0001〜AWC0200、全1,029問です。
        </p>
      </header>

      <section className="space-y-2">
        <h2 className={heading}>ベクトル化に使う文章</h2>
        <p>
          AtCoder の問題ページから日本語の問題文を優先して取り出し、制約・入力形式・出力形式と合わせて
          ひとつのテキストにします。HTML のタグと入出力例は外し、見出し、数式の表記、物語の設定は残します。
          LLM による概要は現在の索引の入力に含まれていません。
        </p>
        <p>
          入力は1問あたり先頭2,048トークンまで使います。
          前処理済みのテキストと、その UTF-8 バイト列から計算した SHA-256 はローカルに保存します。
          ハッシュは入力が同じかを確認するための値です。
        </p>
      </section>

      <section className="space-y-2">
        <h2 className={heading}>コサイン類似度で順位を付ける</h2>
        <p>
          BGE-M3 の ONNX int8 版をローカルで実行し、問題ごとに1本の密ベクトルを作ります。
          各ベクトルの長さを1にそろえると、2本のベクトルの内積がコサイン類似度になります。
          値が大きいほどベクトルの向きが近いため、候補をその値の降順に並べます。
        </p>
        <p>
          自分自身を除いた全問題を比較し、各問題の上位10件の ID を索引に保存します。
          固定の類似度しきい値は設けていないため、候補の近さは問題によって異なります。
          公開サイトではあらかじめ生成した索引を読み込みます。
        </p>
        <p>
          <a href="https://huggingface.co/BAAI/bge-m3" className={link}>BGE-M3 のモデルカード</a>
        </p>
      </section>

      <section className="space-y-2">
        <h2 className={heading}>ページごとの候補表示</h2>
        <ul className="list-disc space-y-1 pl-6">
          <li>個別問題ページでは、その問題の候補を順位順に最大5件表示します。</li>
          <li>
            テーマページでは、索引にある出典それぞれの1位を順に見てから、2位、3位と進みます。
            掲載済みの出典と重複候補を外し、最大5件を表示します。
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className={heading}>候補を読むときの目安</h2>
        <p>
          類似度は候補を探すための値です。解法や出題内容の一致を確かめるには、条件と入出力を比較します。
          たとえば <Link href="/judge/atcoder/awc0049_c" className={link}>AWC0049 C</Link> と
          {" "}<Link href="/judge/atcoder/awc0004_e" className={link}>AWC0004 E</Link> はどちらも条件を満たす区間の個数を数える問題です。
          前者は区間和が K 以下のものを数え、後者は負の値を含みうる数列で区間和がちょうど K のものを数えます。
          似た文章でも、比較条件や負数の扱いで解法が変わります。
        </p>
        <p>
          AWC0001〜AWC0100 を対象にした初回の検証では、既存の19テーマから55問を一つずつ検索し、
          同じテーマの別問題が上位5件に入ったのは27問、上位20件に入ったのは40問でした。
          この件数は、既存テーマに属する候補を見つけられた範囲を示します。
        </p>
      </section>
    </article>
  );
}
