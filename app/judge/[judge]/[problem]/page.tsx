export const dynamicParams = false;

import { notFound } from "next/navigation";
import fs from "fs/promises";
import path from "path";
import Link from "@/app/components/StaticLink";
import ReactMarkdown from "react-markdown";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/dist/katex.min.css";
import SimilarProblems from "@/app/components/SimilarProblems";
import { similarProblemPages } from "@/app/lib/similarProblems";

let overviews: Promise<Partial<Record<string, string>>> | undefined;

function readOverviews() {
  overviews ??= fs.readFile(path.join(process.cwd(), "data/similar/overviews.json"), "utf-8")
    .then((content) => JSON.parse(content));
  return overviews;
}

export async function generateStaticParams() {
  const problemDir = path.join(process.cwd(), "data/problem");
  const problemFiles = await fs.readdir(problemDir);

  const params = [...similarProblemPages];
  const seen = new Set(params.map(({ judge, problem }) => `${judge}/${problem}`));

  for (const filename of problemFiles) {
    if (!filename.endsWith(".json")) continue;

    const filePath = path.join(problemDir, filename);
    const content = await fs.readFile(filePath, "utf-8");
    const problem = JSON.parse(content);

    if (!Array.isArray(problem.sources)) continue;

    for (const s of problem.sources) {
      if (s.judge && s.problem) {
        const key = `${s.judge}/${s.problem}`;
        if (!seen.has(key)) {
          seen.add(key);
          params.push({ judge: s.judge, problem: s.problem });
        }
      }
    }
  }

  return params;
}

export default async function Page({ params }: { params: Promise<{ judge: string; problem: string }> }) {
  const { judge, problem } = await params;

  const problemPath = path.join(process.cwd(), "data/judge", judge, "problem.json");
  try {
    const content = await fs.readFile(problemPath, "utf-8");
    const problems: any[] = JSON.parse(content);
    const problemData = problems.find((p) => p.id === problem);

    if (!problemData) return notFound();
    const overview = (await readOverviews())[`${judge}/${problem}`];

    // ローカル対応問題の探索
    const localProblemDir = path.join(process.cwd(), "data/problem");
    const localFiles = await fs.readdir(localProblemDir);

    const linkedLocalProblems = [];
    for (const f of localFiles) {
      if (!f.endsWith(".json")) continue;
      const content = await fs.readFile(path.join(localProblemDir, f), "utf-8");
      const localProb = JSON.parse(content);
      if (!localProb.sources) continue;

      const match = localProb.sources.some(
        (src: { judge: string; problem: string }) =>
          src.judge === judge && src.problem === problem
      );

      if (match) {
        linkedLocalProblems.push(localProb);
      }
    }

    return (
      <div className="p-6">
        <div className="mb-4">
          <Link href={`/judge/${judge}`} className="text-blue-600 underline">
            ← {judge} に戻る
          </Link>
        </div>

        <h1 className="text-2xl font-bold">{problemData.title}</h1>

        <a
          href={problemData.url}
          className="text-blue-600 underline mt-4 block"
          target="_blank"
          rel="noopener noreferrer"
        >
          公式の問題文
        </a>

        {overview && (
          <section className="mt-8 max-w-3xl space-y-2" aria-labelledby="problem-overview">
            <h2 id="problem-overview" className="text-xl font-semibold">問題の概要（自動生成）</h2>
            <p className="text-sm">正確な条件や入出力は、公式の問題文を確認してください。</p>
            <div className="space-y-3 whitespace-pre-line break-words leading-relaxed [&_ol]:list-decimal [&_ol]:pl-6 [&_pre]:overflow-x-auto [&_ul]:list-disc [&_ul]:pl-6">
              <ReactMarkdown
                remarkPlugins={[remarkMath]}
                rehypePlugins={[rehypeKatex]}
                disallowedElements={["a", "img"]}
                unwrapDisallowed
                skipHtml
              >
                {overview}
              </ReactMarkdown>
            </div>
          </section>
        )}

        {linkedLocalProblems.length > 0 && (
          <>
            <h2 className="mt-8 text-xl font-semibold">対応するローカル問題</h2>
            <ul className="list-disc ml-6 mt-2">
              {linkedLocalProblems.map((lp) => (
                <li key={lp.id}>
                  <Link href={`/problem/${lp.id}`} className="text-blue-600 underline">
                    <ReactMarkdown
                      remarkPlugins={[remarkMath]}
                      rehypePlugins={[rehypeKatex]}
                      components={{ p: ({ node, ...props }) => <span {...props} /> }}
                    >
                      {lp.title}
                    </ReactMarkdown>
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
        <SimilarProblems sources={[{ judge, problem }]} />
      </div>
    );
  } catch {
    return notFound();
  }
}
