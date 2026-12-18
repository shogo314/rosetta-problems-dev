import index from "@/data/similar/problems.json";

export const similarByProblem: Readonly<Partial<Record<string, readonly string[]>>> = index;

export const similarProblemPages = Object.keys(index).map((key) => {
  const [judge, problem] = key.split("/");
  return { judge, problem };
});
