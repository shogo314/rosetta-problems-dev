import Link from "@/app/components/StaticLink";
import aojProblems from "@/data/judge/aoj/problem.json";
import dojProblems from "@/data/judge/doj/problem.json";
import samcodingProblems from "@/data/judge/samcoding/problem.json";
import shareOjProblems from "@/data/judge/share-oj/problem.json";
import atcoderProblems from "@/data/judge/atcoder/problem.json";
import yosupoProblems from "@/data/judge/yosupo/problem.json";
import { similarByProblem } from "@/app/lib/similarProblems";

const titles = new Map<string, string>([
  ...aojProblems.map(({ id, title }) => [`aoj/${id}`, title] as const),
  ...dojProblems.map(({ id, title }) => [`doj/${id}`, title] as const),
  ...samcodingProblems.map(({ id, title }) => [`samcoding/${id}`, title] as const),
  ...shareOjProblems.map(({ id, title }) => [`share-oj/${id}`, title] as const),
  ...atcoderProblems.map(({ id, title }) => [`atcoder/${id}`, title] as const),
  ...yosupoProblems.map(({ id, title }) => [`yosupo/${id}`, title] as const),
]);

type Source = { judge?: string; problem?: string };

export default function SimilarProblems({ sources }: { sources: readonly Source[] }) {
  const sourceIds = new Set(sources.flatMap(({ judge, problem }) =>
    judge && problem ? [`${judge}/${problem}`] : []
  ));
  const rankings = Array.from(sourceIds, (id) => similarByProblem[id] ?? []);
  const candidates = new Set<string>();

  // Interleave rankings so that each source can contribute to a theme page.
  const depth = Math.max(0, ...rankings.map((ranking) => ranking.length));
  for (let rank = 0; rank < depth && candidates.size < 5; rank++) {
    for (const ranking of rankings) {
      const id = ranking[rank];
      if (id && !sourceIds.has(id) && titles.has(id)) {
        candidates.add(id);
        if (candidates.size === 5) break;
      }
    }
  }

  if (!candidates.size) return null;

  return (
    <section aria-labelledby="similar-problems">
      <h2 id="similar-problems" className="mt-8 text-xl font-semibold">似た問題</h2>
      <ul className="list-disc ml-6 mt-2">
        {Array.from(candidates, (id) => (
          <li key={id}>
            <Link href={`/judge/${id}`} className="text-blue-600 underline">
              {titles.get(id)} <span className="text-sm">({id})</span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm">
        <Link href="/similarity" className="text-blue-600 underline">
          類似度の計算と候補の選び方
        </Link>
      </p>
    </section>
  );
}
