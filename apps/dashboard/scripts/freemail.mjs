// Copies config/freemail_domains.txt (the single source of truth) into a tracked TS module, so the
// form can reject free-mail domains without reading files outside apps/dashboard at runtime.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const source = join(root, "..", "..", "config", "freemail_domains.txt");

export function freemailModule(text) {
  const list = text.split(/\r?\n/).map((l) => l.trim().toLowerCase()).filter((l) => l && !l.startsWith("#"));
  return `// GENERATED from config/freemail_domains.txt by scripts/bootstrap.mjs. Do not edit by hand.\nexport const FREEMAIL_DOMAINS: readonly string[] = ${JSON.stringify(list, null, 2)};\n`;
}

/** Skips quietly when the config file is outside the checkout (the tracked copy then stays in use). */
export function writeFreemail() {
  if (!existsSync(source)) return false;
  writeFileSync(join(root, "src", "lib", "generated", "freemail.ts"), freemailModule(readFileSync(source, "utf8")));
  return true;
}
