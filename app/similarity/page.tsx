import type { Metadata } from "next";
import Link from "@/app/components/StaticLink";
import { similarProblemPages } from "@/app/lib/similarProblems";

export const metadata: Metadata = {
  title: "「似た問題」の選び方 | Rosetta Problems",
  description: "競技プログラミングの問題概要をベクトル化し、コサイン類似度で候補を選ぶ方法を説明します。",
};

const heading = "text-xl font-semibold";
const link = "text-blue-600 underline";
const abcCount = similarProblemPages.filter(({ judge, problem }) =>
  judge === "atcoder" && /^(abc|arc)/.test(problem)
).length;
const awcCount = similarProblemPages.filter(({ judge, problem }) =>
  judge === "atcoder" && problem.startsWith("awc")
).length;
const pastCount = similarProblemPages.filter(({ judge, problem }) =>
  judge === "atcoder" && problem.startsWith("past")
).length;
const aojCount = similarProblemPages.filter(({ judge }) => judge === "aoj").length;
const dojCount = similarProblemPages.filter(({ judge }) => judge === "doj").length;
const samcodingCount = similarProblemPages.filter(({ judge }) => judge === "samcoding").length;
const shareOjCount = similarProblemPages.filter(({ judge }) => judge === "share-oj").length;

export default function SimilarityPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-8 leading-relaxed">
      <header className="space-y-3">
        <h1 className="text-2xl font-bold">「似た問題」の選び方</h1>
        <p>
          自動生成した問題の概要を BGE-M3 でベクトル化し、文章の内容が近い候補を問題ページに最大5件表示します。
          比較対象は AtCoder Beginner Contest（ABC）の本文取得済み{abcCount.toLocaleString("ja-JP")}問、
          AtCoder Weekday Contest の AWC0001〜AWC0221 の本文取得済み{awcCount.toLocaleString("ja-JP")}問、
          アルゴリズム実技検定（PAST）の本文取得済み{pastCount.toLocaleString("ja-JP")}問、
          Aizu Online Judge（AOJ）の本文取得済み{aojCount.toLocaleString("ja-JP")}問、
          DOJ のページから本文を抽出できた{dojCount.toLocaleString("ja-JP")}問、
          SamCoding の公開 sitemap に載っている{samcodingCount.toLocaleString("ja-JP")}問、
          {shareOjCount > 0 && `ShareOJ の本文取得済み${shareOjCount.toLocaleString("ja-JP")}問、`}
          Library Checker の公式一覧に載っている236問です。
        </p>
      </header>

      <section className="space-y-2">
        <h2 className={heading}>ベクトル化に使う文章</h2>
        <p>
          各ジャッジの問題文から、Qwen3-8B で日本語の概要を生成します。
          入力として与えられるもの、初期状態、操作のルール、求めるものを残し、
          物語や入出力の書式などを省くよう指示しています。索引には個別問題ページに掲載する概要を使います。
          生成時に条件が抜けたり変わったりすることがあるため、正確な条件は公式の問題文で確認してください。
        </p>
        <p>
          入力は1問あたり先頭4,096トークンまで使います。
          ベクトルを再利用できるよう、概要の SHA-256 とベクトルをローカルに保存します。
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
          5,817問を候補にした検証では、既知の類題が上位5件に入ったのは、30問中、前処理済みの原文で1問、
          概要で11問、両方の順位を同じ重みで統合した場合は6問でした。
        </p>
      </section>
    </article>
  );
}
