// Fails when the initial JavaScript (scripts and modulepreloads in dist/index.html, gzipped)
// exceeds the budget in docs/TESTING.md. Writes a line to the GitHub job summary when available.
import { appendFileSync, readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";

const BUDGET_KB = 250;
const html = readFileSync("dist/index.html", "utf8");
const files = [...html.matchAll(/(?:src|href)="\/(assets\/[^"]+\.js)"/g)].map((match) => match[1]);
const bytes = files.reduce(
  (total, file) => total + gzipSync(readFileSync(`dist/${file}`)).length,
  0,
);
const kb = bytes / 1024;
const line = `Initial JS (gzip): ${kb.toFixed(1)} KB of ${BUDGET_KB} KB budget (${files.length} files)`;
console.log(line);
if (process.env.GITHUB_STEP_SUMMARY) {
  appendFileSync(process.env.GITHUB_STEP_SUMMARY, `- ${line}\n`);
}
if (kb > BUDGET_KB) {
  console.error("Bundle over budget");
  process.exit(1);
}
