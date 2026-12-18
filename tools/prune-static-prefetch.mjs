import { readdir, unlink } from "node:fs/promises";
import { basename, join } from "node:path";

const pagesFileLimit = 20_000;

async function prune(directory) {
  let kept = 0;
  let removed = 0;
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) {
      const child = await prune(path);
      kept += child.kept;
      removed += child.removed;
    } else if (/^__next\..*\.txt$/.test(basename(path))) {
      // StaticLink disables segmented prefetch. On click, Next.js uses the route's .txt payload.
      await unlink(path);
      removed++;
    } else {
      kept++;
    }
  }
  return { kept, removed };
}

const { kept, removed } = await prune("out");
console.log(`Static export: ${kept} files retained, ${removed} prefetch files removed`);
if (kept > pagesFileLimit) {
  throw new Error(`Cloudflare Pages file limit exceeded: ${kept} > ${pagesFileLimit}`);
}
