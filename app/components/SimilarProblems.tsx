import Link from "next/link";
import atcoderProblems from "@/data/judge/atcoder/problem.json";
import atcoderSimilar from "@/data/similar/atcoder.json";

const similarById: Readonly<Partial<Record<string, readonly string[]>>> = atcoderSimilar;
const titles = new Map(atcoderProblems.map(({ id, title }) => [id, title]));

type Source = { judge?: string; problem?: string };

export default function SimilarProblems({ sources }: { sources: readonly Source[] }) {
  const sourceIds = new Set(sources.flatMap(({ judge, problem }) =>
    judge === "atcoder" && problem ? [problem] : []
  ));
  const rankings = Array.from(sourceIds, (id) => similarById[id] ?? []);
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
            <Link href={`/judge/atcoder/${id}`} className="text-blue-600 underline">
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
