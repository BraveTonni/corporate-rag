import { readdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const root = "lib/sdk/generated";
const banner = "// @ts-nocheck\n";

async function files(dir) {
  const entries = await readdir(dir, { withFileTypes: true });
  const groups = await Promise.all(
    entries.map((entry) => {
      const path = join(dir, entry.name);
      return entry.isDirectory() ? files(path) : [path];
    }),
  );
  return groups.flat();
}

for (const path of await files(root)) {
  if (!path.endsWith(".ts")) continue;
  const source = await readFile(path, "utf8");
  if (!source.startsWith(banner)) await writeFile(path, banner + source);
}
