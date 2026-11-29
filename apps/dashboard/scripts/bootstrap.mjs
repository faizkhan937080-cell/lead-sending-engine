// Writes package.json and tsconfig.json from manifest.mjs (both are git-ignored by design).
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { pkg, tsconfig } from "../manifest.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
writeFileSync(join(root, "package.json"), JSON.stringify(pkg, null, 2) + "\n");
writeFileSync(join(root, "tsconfig.json"), JSON.stringify(tsconfig, null, 2) + "\n");
console.log("package.json and tsconfig.json written");
