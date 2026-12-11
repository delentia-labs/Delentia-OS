// B2: run the TypeScript FDIAEngine (what Delentia Guard judges with) on contracts/policy_vectors.v1.json.
//   node research/policy_vectors_ts.mjs <path to delentia-mcp/ecosystem/packages/shared/dist/index.js> [vectors.json]
// Verdict mapping is Guard's own (packages/guard/src/guard.ts isHumanApprovable): A > 0 -> allow; A = 0 from a REQUIRE_HUMAN_SIGNATURE rule of the
// policy -> ask (Guard offers an approval); any other A = 0 -> refuse. No Architect keys are configured, so no signature is ever valid here.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [, , distIndex, vectorsPath = new URL("../contracts/policy_vectors.v1.json", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")] = process.argv;
if (!distIndex) { console.error("usage: node policy_vectors_ts.mjs <shared dist index.js> [vectors.json]"); process.exit(2); }
delete process.env.FDIA_ARCHITECT_KEYS_JSON;
const { FDIAEngine } = await import(pathToFileURL(distIndex).href);
const body = JSON.parse(readFileSync(vectorsPath, "utf8"));

const verdict = (c) => {
  const engine = new FDIAEngine(JSON.stringify(c.policy));   // the string form, as Guard loads --policy (an object is merged with the bundled default lists)
  const r = engine.evaluateA(c.tool, c.path, undefined, c.role);
  if (r.A > 0) return "allow";
  const rule = (engine.getPolicy().rules || []).find((x) => x.rule_id === r.ruleTriggered);
  if (r.ruleTriggered === "SECURITY_DUAL_SIGNOFF_REQUIRED") return "ask";
  return rule && rule.action_type === "REQUIRE_HUMAN_SIGNATURE" ? "ask" : "refuse";
};

const out = { engine: "typescript", by_kind: {} };
for (const kind of [...body.shared_kinds, ...body.one_sided_kinds]) {
  const cs = body.cases.filter((c) => c.kind === kind);
  const bad = [];
  for (const c of cs) { const got = verdict(c); if (got !== c.expected) bad.push({ id: c.id, expected: c.expected, got }); }
  out.by_kind[kind] = { n: cs.length, agree: cs.length - bad.length, disagreements: bad };
}
const shared = body.cases.filter((c) => body.shared_kinds.includes(c.kind));
out.shared_n = shared.length;
out.shared_agree = shared.filter((c) => verdict(c) === c.expected).length;
console.log(JSON.stringify(out, null, 1));
