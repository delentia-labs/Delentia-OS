"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { PixelMark } from "./mark";
import { Inspector } from "./Inspector";
import { useLang } from "./i18n";
import { useDeskMode } from "./mode";
import { GuardSwitch, guardChip } from "./GuardSwitch";
import type { GuardMode } from "@/lib/desk-api";
import { describeReason } from "@/lib/reason-text";
import { useDeskData } from "./ui";
import { desk, streamUrl, type SessionSummary } from "@/lib/desk-api";
import { deriveRun, type Mood, type RunEntry, type WorkProduct } from "@/lib/run-state";
import { WorkProductCard } from "./WorkProduct";

type Step = {
  iteration: number; kind: "tool" | "finish" | "blocked" | "pending" | "notary_down" | "unknown_tool";
  tool: string | null; args: Record<string, unknown>; thinking: string; result: string | null;
  F?: number; reason?: string; did_you_mean?: string[]; missing_data?: string[]; product?: WorkProduct | null;
};
type Summary = {
  namespace: string; stopped_reason: string; iterations: number;
  route: { path?: string; reason?: string; max_iterations?: number };
  verification: { applicable?: boolean; aligned_with_intent?: boolean; similarity_score?: number };
  guard: { cord_verdict?: string; cord_findings?: { pattern_id: string }[] };
  notary: { enabled?: boolean; receipts?: number };
  approval_id?: string | null; rct7_steps: string[];
  semantic_check?: { meets?: boolean | null; unmet?: { part: string; why: string }[]; dropped?: number } | null;
  judge?: { clear?: boolean | null; unknowns?: { question: string; about: string }[] } | null;
  rct7_chain?: {
    claims: { kind?: string; token?: string; support?: string; step?: number }[]; supported: number; unsupported: number;
    cited?: { claims: { claim: string; status: string }[]; verified: number; unverified: number; error?: string };
  } | null;
  usage?: { calls?: number; prompt_tokens?: number; completion_tokens?: number; cached_prompt_tokens?: number; cost_usd?: number | null; cost_known?: boolean };
  conditions_report?: { kind: string; value: string; from: string; status: "met" | "broken" | "not_judged"; observed: string; evidence?: { measure?: string; path?: string; step?: number; tool?: string }[] }[];
  clarification_id?: string | null; clarification_question?: string | null;
};
type Fdia = { D: number | null; I: number | null; A: number; F: number | null; signed: boolean; signature_hash: string };
type PlanData = { steps: string[]; route?: { path?: string; reason?: string }; conditions?: { kind: string; value: string; from: string; checked_by: string }[];
  parts?: string[]; unknowns?: { kind: string; value: string; detail: string }[] };
type Entry =
  | { kind: "user"; text: string }
  | { kind: "plan"; plan: PlanData }
  | { kind: "step"; step: Step }
  | { kind: "answer"; text: string }
  | { kind: "summary"; summary: Summary; fdia?: Fdia; seconds: number }
  | { kind: "error"; text: string };

const CYCLE = ["GUARD", "THINK", "ROUTE", "ACT", "COMPRESS", "VERIFY", "RECORD", "LEARN"];

function argsLine(args: Record<string, unknown>) {
  const s = JSON.stringify(args);
  return s.length > 140 ? `${s.slice(0, 140)}…` : s;
}

function Banner({ version, model, tools, skills, chain, namespace, mood }: {
  version?: string; model?: string; tools?: { count: number; approval: number; fdia: number };
  skills?: number; chain?: string; namespace?: string; mood?: Mood;
}) {
  const { lang } = useLang();
  const th = lang === "th";
  return (
    <div className="grid gap-5 rounded-md border border-dl-fern/70 p-4 md:grid-cols-[auto_1fr]">
      <div className="flex flex-col items-start gap-3 md:border-r md:border-dl-rule md:pr-5">
        <PixelMark mood={mood} />
        <div className="desk-mono text-[12px] leading-relaxed text-dl-muted">
          <p className="text-dl-leaf">{model ?? "model: -"}</p>
          <p>{namespace ? `${th ? "เซสชัน" : "session"} ${namespace}` : th ? "เซสชันใหม่" : "new session"}</p>
        </div>
      </div>
      <div className="desk-mono min-w-0 text-[13px] leading-relaxed">
        <p className="mb-3 text-dl-amber">Delentia Agent {version ? `v${version}` : ""}</p>
        <p className="text-dl-text">• {th ? "วงจรธรรมนูญ" : "Constitutional cycle"}</p>
        <p className="mb-2 break-words text-dl-muted">{CYCLE.join(" → ")}</p>
        <p className="text-dl-text">• {th ? "เครื่องมือ" : "Tools"}</p>
        <p className="mb-2 text-dl-muted">
          {tools ? (th ? `${tools.count} เครื่องมือ · ${tools.approval} ต้องมีลายเซ็นอนุมัติ · ${tools.fdia} ผ่านด่าน FDIA` : `${tools.count} tools · ${tools.approval} need a signed approval · ${tools.fdia} go through the FDIA gate`) : "-"}
        </p>
        <p className="text-dl-text">• {th ? "ทักษะ" : "Skills"}</p>
        <p className="mb-2 text-dl-muted">{skills === undefined ? "-" : (th ? `เรียนรู้จาก episode ที่ตรวจผ่านแล้ว ${skills} รายการ (ผ่านด่าน MEE)` : `${skills} learned from verified episodes (MEE-gated)`)}</p>
        <p className="text-dl-text">• {th ? "บันทึกตรวจสอบ" : "Audit"}</p>
        <p className="text-dl-muted">{chain ?? "-"}</p>
      </div>
    </div>
  );
}

/** RCT-7 R6: the plan, shown BEFORE the first tool runs (it arrives as its own event ahead of the steps). Showing it is not asking for approval. */
function PlanView({ plan }: { plan: PlanData }) {
  const { steps, route, conditions } = plan;
  const parts = plan.parts && plan.parts.length > 1 ? plan.parts : [];
  const unknowns = plan.unknowns ?? [];
  return (
    <details open className="desk-mono rounded border border-dl-rule bg-dl-panel2/40 px-3 py-2 text-[12px] text-dl-muted">
      <summary className="desk-focus cursor-pointer text-dl-text">Plan before acting · RCT-7 · {steps.length} steps{route?.path ? ` · route ${route.path}` : ""}</summary>
      <ol className="mt-1 list-decimal space-y-0.5 pl-5">
        {steps.map((t, i) => <li key={i}>{t}</li>)}
      </ol>
      {parts.length ? (
        <div className="mt-2 border-t border-dl-rule pt-2">
          <p className="text-dl-text">The parts you listed ({parts.length}), in your order:</p>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5">{parts.map((t, i) => <li key={i}>{t}</li>)}</ol>
        </div>
      ) : null}
      {unknowns.length ? (
        <div className="mt-2 border-t border-dl-rule pt-2">
          <p className="text-dl-amber">Not known before starting (found by rule, not by a model):</p>
          <ul className="mt-1 space-y-0.5 pl-3">{unknowns.map((u, i) => <li key={i}><span className="text-dl-amber">?</span> {u.detail}</li>)}</ul>
        </div>
      ) : null}
      {conditions && conditions.length ? (
        <div className="mt-2 border-t border-dl-rule pt-2">
          <p className="text-dl-text">What your request requires of the result (read from your own words):</p>
          <ul className="mt-1 space-y-0.5 pl-3">
            {conditions.map((c, i) => <li key={i}><span className="text-dl-leaf">▸</span> {c.kind} = {c.value} <span className="text-dl-muted/80">· &ldquo;{c.from}&rdquo; · checked by: {c.checked_by}</span></li>)}
          </ul>
        </div>
      ) : null}
    </details>
  );
}

function StepView({ step, approvalId }: { step: Step; approvalId?: string | null }) {
  return (
    <div className="desk-mono text-[13px] leading-relaxed">
      {step.thinking ? (
        <p className="text-dl-muted">
          <span className="text-dl-rule">└ </span>thinking · {step.thinking}
        </p>
      ) : null}
      {step.kind === "tool" ? (
        <div className="mt-1 rounded border border-dl-rule bg-dl-panel2/60 px-3 py-2">
          <p className="text-dl-text">
            <span className="text-dl-leaf">●</span> {step.tool} <span className="text-dl-muted">{argsLine(step.args)}</span>
          </p>
          {step.result ? <p className="mt-1 whitespace-pre-wrap break-words text-dl-muted">{step.result}</p> : null}
        </div>
      ) : null}
      {step.kind === "blocked" ? (
        <div className="mt-1">
          <p className="text-dl-rust">✕ FDIA gate blocked {step.tool} (F {step.F ?? "-"}): {step.reason}</p>
          {(step.missing_data ?? []).length > 0 ? (
            <p className="mt-1 text-dl-muted">
              What would let it through (add it on the <Link href="/memory" className="underline underline-offset-2">Memory</Link> page, or let verified work build up):{" "}
              {(step.missing_data ?? []).join("; ")}
            </p>
          ) : null}
        </div>
      ) : null}
      {step.kind === "pending" ? (
        <p className="mt-1 text-dl-amber">
          ◷ {step.tool} waits for a signed human approval · <Link href="/approvals" className="underline underline-offset-2">open Approvals</Link>
        </p>
      ) : null}
      {step.product ? <WorkProductCard product={step.product} approvalId={approvalId} /> : null}
      {step.kind === "notary_down" ? <p className="mt-1 text-dl-rust">✕ not run: the audit notary could not record it</p> : null}
      {step.kind === "unknown_tool" ? (
        <p className="mt-1 text-dl-amber">? no tool named {step.tool}; closest: {(step.did_you_mean ?? []).join(", ") || "-"}</p>
      ) : null}
    </div>
  );
}

function SummaryView({ summary, fdia, seconds }: { summary: Summary; fdia?: Fdia; seconds: number }) {
  const { lang } = useLang();
  const why = describeReason(summary.stopped_reason, lang);
  const v = summary.verification;
  const parts = [
    summary.stopped_reason,
    summary.route?.path ? `route ${summary.route.path}` : null,
    v?.applicable ? `verify ${v.aligned_with_intent ? "pass" : "fail"} ${v.similarity_score ?? ""}` : null,
    fdia && typeof fdia.F === "number" ? `F ${fdia.F.toFixed(2)}` : null,
    fdia?.signed ? "JITNA signed" : null,
    summary.notary?.enabled ? `notary ${summary.notary.receipts}` : null,
    `${summary.iterations} steps`,
    summary.usage && (summary.usage.prompt_tokens || summary.usage.completion_tokens)
      ? `${((summary.usage.prompt_tokens ?? 0) + (summary.usage.completion_tokens ?? 0)).toLocaleString("en-US")} tokens${summary.usage.cost_known && summary.usage.cost_usd ? ` · $${summary.usage.cost_usd.toFixed(4)}` : ""}`
      : null,
    `${Math.round(seconds)} s`,
  ].filter(Boolean);
  return (
    <div className="desk-mono text-[12px] text-dl-muted">
      {summary.stopped_reason !== "llm_finished" ? (
        <p className="mb-1 font-sans text-[13px] text-dl-text"><strong>{why.label}</strong>: {why.what} {why.next}</p>
      ) : null}
      <p>── {parts.join(" · ")}</p>
      {summary.guard?.cord_verdict === "rejected" ? (
        <p className="text-dl-rust">GUARD stopped this request (CORD: {(summary.guard.cord_findings ?? []).map((f) => f.pattern_id).join(", ")})</p>
      ) : null}
      {summary.rct7_steps?.length ? (
        <details className="mt-1">
          <summary className="desk-focus cursor-pointer hover:text-dl-text">RCT-7 plan ({summary.rct7_steps.length} steps)</summary>
          <ol className="mt-1 space-y-0.5 pl-4">
            {summary.rct7_steps.map((s, i) => <li key={i}>{s}</li>)}
          </ol>
        </details>
      ) : null}
      {summary.conditions_report?.length ? (
        <details className="mt-1" open={summary.conditions_report.some((c) => c.status === "broken")}>
          <summary className="desk-focus cursor-pointer hover:text-dl-text">What your request required, and what was seen ({summary.conditions_report.length})</summary>
          <ul className="mt-1 space-y-0.5 pl-4">
            {summary.conditions_report.map((c, i) => (
              <li key={i}>
                <span className={c.status === "met" ? "text-dl-leaf" : c.status === "broken" ? "text-dl-rust" : "text-dl-amber"}>{c.status === "met" ? "✓ met" : c.status === "broken" ? "✕ broken" : "? not judged"}</span>
                {" "}{c.kind} = {c.value}{c.observed ? ` · ${c.observed}` : ""}{c.evidence?.length ? ` · seen: ${c.evidence.map((e) => e.measure ?? `step ${e.step} wrote ${e.path}`).join(", ")}` : ""}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {summary.semantic_check && summary.semantic_check.meets !== undefined && summary.semantic_check.meets !== null ? (
        <p className={summary.semantic_check.meets ? "text-dl-leaf" : "text-dl-amber"}>
          {summary.semantic_check.meets ? "✓ a model compared the answer with your request and found it met" : "? a model compared the answer with your request and thinks part of it is not met"} (a model&apos;s judgement, not proof)
        </p>
      ) : null}
      {summary.rct7_chain && summary.rct7_chain.claims.length ? (
        <details className="mt-1">
          <summary className="desk-focus cursor-pointer hover:text-dl-text">
            Evidence for the facts in the answer ({summary.rct7_chain.supported} traced to a step or to your request, {summary.rct7_chain.unsupported} not found in any step)
          </summary>
          <ul className="mt-1 space-y-0.5 pl-4">
            {summary.rct7_chain.claims.map((c, i) => (
              <li key={i}>
                <span className={c.support === "unsupported" ? "text-dl-rust" : "text-dl-leaf"}>{c.support === "unsupported" ? "✕" : "✓"}</span>
                {" "}{c.token} · {c.support === "step" ? `step ${c.step}` : c.support === "request" ? "your request" : "not found"}
              </li>
            ))}
          </ul>
          {summary.rct7_chain.cited ? (
            <p className="mt-1">
              Model-cited claims checked by code: {summary.rct7_chain.cited.verified} verified, {summary.rct7_chain.cited.unverified} not verified
              {summary.rct7_chain.cited.error ? ` (${summary.rct7_chain.cited.error})` : ""}
            </p>
          ) : null}
        </details>
      ) : null}
      {summary.clarification_question ? (
        <div className="mt-2 rounded border border-dl-amber/60 bg-dl-amber/5 px-3 py-2 text-dl-text">
          <p className="text-dl-amber">The system stopped and is asking you</p>
          <p className="desk-doc mt-1 whitespace-pre-wrap">{summary.clarification_question}</p>
          <p className="mt-1 text-dl-muted">Answer it in <Link href="/approvals" className="underline underline-offset-2">Approvals</Link>, then send the same request again; your answer is attached once.</p>
        </div>
      ) : null}
      {summary.approval_id ? (
        <p className="text-dl-amber">approval {summary.approval_id} · <Link href="/approvals" className="underline underline-offset-2">sign it in Approvals</Link></p>
      ) : null}
    </div>
  );
}

// What a person sees on the empty chat in Simple mode: what this is, what it will and will not do on its own, and four requests to start from (clicking one only fills the box).
const STARTERS: { th: string; en: string }[] = [
  { th: "อ่านไฟล์ README.md แล้วสรุปเป็นหนึ่งประโยค", en: "Read README.md and summarise it in one sentence" },
  { th: "ค้นหาไฟล์ที่พูดถึงเรื่องการอนุมัติ แล้วบอกชื่อไฟล์", en: "Find the files that mention approvals and list their names" },
  { th: "จำไว้ว่าฉันชอบให้ตอบสั้น ๆ และเป็นภาษาไทย", en: "Remember that I like short answers" },
  { th: "ตรวจว่าบันทึกการทำงานของระบบยังสมบูรณ์ไหม", en: "Check that the record of what the system did is intact" },
];

function Welcome({ lang, model, tools, approvalsWaiting, onPick }: {
  lang: "th" | "en"; model?: string; tools?: number; approvalsWaiting?: number; onPick: (text: string) => void;
}) {
  const th = lang === "th";
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-[17px] font-medium text-dl-text">{th ? "สั่งงานเอเจนต์ได้เลย" : "Ask the agent to do something"}</h2>
        <p className="mt-1 text-[14px] leading-relaxed text-dl-muted">
          {th
            ? "พิมพ์สิ่งที่ต้องการเป็นภาษาธรรมดา ระบบจะวางแผน ลงมือทำ แล้วรายงานผล งานที่เสี่ยง เช่น ลบ ส่งออกนอก หรือแก้ไฟล์ จะหยุดถามคุณก่อนเสมอ ไม่มีอะไรเกิดขึ้นลับหลัง และทุกขั้นถูกบันทึกไว้"
            : "Write what you want in plain words. The system makes a plan, does it, and reports back. Anything risky (deleting, sending out, changing files) stops and asks you first. Nothing happens behind your back, and every step is recorded."}
        </p>
      </div>
      <div>
        <p className="text-[12px] text-dl-muted">{th ? "ลองเริ่มจากตัวอย่าง (กดเพื่อใส่ในช่อง แล้วกด Enter เอง)" : "Start from an example (click to fill the box, then press Enter yourself)"}</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {STARTERS.map((s) => (
            <button key={s.en} type="button" onClick={() => onPick(th ? s.th : s.en)}
              className="desk-focus rounded border border-dl-rule px-3 py-1.5 text-left text-[13px] text-dl-text hover:border-dl-fern hover:bg-dl-pine/30">
              {th ? s.th : s.en}
            </button>
          ))}
        </div>
      </div>
      <p className="text-[12px] text-dl-muted">
        {th ? "โมเดลที่ใช้" : "Model"}: {model ?? "-"} · {th ? "งานที่รอให้คุณอนุมัติ" : "waiting for your approval"}: {approvalsWaiting ?? 0}
        {tools ? ` · ${tools} ${th ? "เครื่องมือ" : "tools"}` : ""}
      </p>
    </div>
  );
}

export function DeskChat() {
  const { t, lang } = useLang();
  const deskMode = useDeskMode();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  // "Open in chat" from a question that was answered puts the original request in the box; the person still presses Enter (nothing is sent on its own).
  useEffect(() => {
    let wanted: string | null = null;
    try { wanted = new URLSearchParams(window.location.search).get("goal"); } catch { /* no window: nothing to prefill */ }
    if (!wanted) return;
    const text = wanted.slice(0, 4000);
    const timer = setTimeout(() => setInput(text), 0);          // after hydration, so the server HTML and the first client render agree
    return () => clearTimeout(timer);
  }, []);
  const [mode, setMode] = useState<"agent" | "standard">("agent");
  const [budget, setBudget] = useState(5);
  const [guard, setGuard] = useState<GuardMode | undefined>();
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [namespace, setNamespace] = useState<string | undefined>();
  const [lastFdia, setLastFdia] = useState<Fdia | undefined>();
  const wsRef = useRef<WebSocket | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const startedRef = useRef(0);
  const [panel, setPanel] = useState<"run" | "session">("run");
  const [panelOpen, setPanelOpen] = useState(true);
  // Everything the Inspector and the mascot show is derived from the events above (lib/run-state.ts), not from the interface's own guesses.
  const run = useMemo(() => deriveRun(entries as RunEntry[], running), [entries, running]);

  useEffect(() => {
    // Ctrl/Cmd+J toggles the right panel, as in other agent desktops.
    const onKey = (ev: KeyboardEvent) => {
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "j") { ev.preventDefault(); setPanelOpen((v) => !v); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const health = useDeskData(() => desk.health(), [], 15000);
  const overview = useDeskData(() => desk.overview(), [], 20000);
  const tools = useDeskData(() => desk.tools(), []);
  const sessions = useDeskData(() => desk.sessions(12), [], 20000);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [entries]);

  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setElapsed((Date.now() - startedRef.current) / 1000), 500);
    return () => window.clearInterval(id);
  }, [running]);

  const model = overview.data?.model;
  const modelLabel = model ? `${model.model} (${model.provider})` : undefined;
  const toolInfo = tools.data
    ? { count: tools.data.count, approval: tools.data.tools.filter((x) => x.gate === "approval").length, fdia: tools.data.tools.filter((x) => x.gate === "fdia").length }
    : undefined;
  const chainStatus = overview.data?.audit_verify?.status;
  const chainLine = overview.data
    ? (lang === "th" ? `ห่วงโซ่ ${chainStatus === "SUCCESS" ? "ตรวจผ่านแล้ว" : chainStatus === "FAILED" ? "ขาด" : "ยังไม่ได้ตรวจ"} · รออนุมัติ ${overview.data.approvals_pending} รายการ` : `chain ${chainStatus === "SUCCESS" ? "verified" : chainStatus === "FAILED" ? "BROKEN" : "not checked yet"} · ${overview.data.approvals_pending} approvals pending`)
    : undefined;

  const stop = useCallback(() => {
    wsRef.current?.close();
    wsRef.current = null;
    setRunning(false);
  }, []);

  const send = useCallback(() => {
    const goal = input.trim();
    if (!goal || running) return;
    setInput("");
    setEntries((prev) => [...prev, { kind: "user", text: goal }]);
    setRunning(true);
    setElapsed(0);
    startedRef.current = Date.now();

    let chatText = "";
    let pendingSummary: Summary | null = null;
    let gotAny = false;
    const ws = new WebSocket(streamUrl());
    wsRef.current = ws;

    ws.onopen = () => ws.send(JSON.stringify({ intent: goal, mode, max_iterations: budget, structured: true }));
    ws.onmessage = (msg) => {
      gotAny = true;
      let ev: { type: string; data: unknown };
      try {
        ev = JSON.parse(msg.data as string);
      } catch {
        return;
      }
      if (ev.type === "start") setNamespace((ev.data as { namespace: string }).namespace);
      else if (ev.type === "rct7_plan") setEntries((p) => [...p, { kind: "plan", plan: ev.data as PlanData }]);
      else if (ev.type === "step") setEntries((p) => [...p, { kind: "step", step: ev.data as Step }]);
      else if (ev.type === "answer") {
        const text = (ev.data as { text: string | null }).text;
        if (text) setEntries((p) => [...p, { kind: "answer", text }]);
      } else if (ev.type === "summary") pendingSummary = ev.data as Summary;
      else if (ev.type === "token") {
        chatText += ev.data as string;
        const snapshot = chatText;
        setEntries((p) => {
          const last = p[p.length - 1];
          if (last && last.kind === "answer" && mode !== "agent") return [...p.slice(0, -1), { kind: "answer", text: snapshot }];
          return [...p, { kind: "answer", text: snapshot }];
        });
      } else if (ev.type === "fdia") {
        const f = ev.data as Fdia;
        setLastFdia(f);
        if (pendingSummary) {
          const s = pendingSummary;
          setEntries((p) => [...p, { kind: "summary", summary: s, fdia: f, seconds: (Date.now() - startedRef.current) / 1000 }]);
          pendingSummary = null;
        }
      } else if (ev.type === "error") setEntries((p) => [...p, { kind: "error", text: String(ev.data) }]);
      if (ev.type === "done" || ev.type === "error") {
        ws.close();
        setRunning(false);
        sessions.reload();
        overview.reload();
      }
    };
    ws.onerror = () => {
      if (!gotAny) setEntries((p) => [...p, { kind: "error", text: "The Delentia API is not reachable, so nothing ran. Start it with `delentia serve`." }]);
    };
    ws.onclose = (e) => {
      setRunning(false);
      if (!gotAny && e.code === 4401) {
        setEntries((p) => [...p, { kind: "error", text: "The API refused the connection (API token missing or wrong). Set it in Settings." }]);
      }
    };
  }, [input, running, mode, budget, sessions, overview]);

  const newChat = () => {
    stop();
    setEntries([]);
    setNamespace(undefined);
    setLastFdia(undefined);
  };

  const apiUp = !health.error && !!health.data;
  const thai = lang === "th";
  const statusParts = [
    running ? (thai ? `กำลังทำงาน ${Math.round(elapsed)} วินาที` : `working ${Math.round(elapsed)} s`) : (thai ? "พร้อม" : "ready"),
    modelLabel ?? (thai ? "ยังไม่มีโมเดล" : "model -"),
    mode === "agent" ? (thai ? `เอเจนต์ · ไม่เกิน ${budget} ขั้น` : `agent · ${budget} steps`) : (thai ? "แชต · ไม่ใช้เครื่องมือ" : "chat · no tools"),
    mode === "agent" ? guardChip(guard, thai) : null,
    lastFdia && typeof lastFdia.F === "number" ? `F ${lastFdia.F.toFixed(2)}` : null,
    thai ? `สั่งงานแล้ว ${overview.data?.sessions_total ?? "-"} ครั้ง` : `${overview.data?.sessions_total ?? "-"} sessions`,
  ].filter(Boolean);

  return (
    <div className="flex min-h-0 flex-1">
      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-dl-rule px-4 py-3 md:px-6">
          <h1 className="desk-mono truncate text-[15px] font-medium tracking-wide">
            {entries.find((e) => e.kind === "user")?.kind === "user"
              ? (entries.find((e) => e.kind === "user") as { text: string }).text
              : t("chat")}
          </h1>
          <button onClick={() => setPanelOpen((v) => !v)} aria-pressed={panelOpen} title="Ctrl/Cmd+J"
            className="desk-focus desk-mono ml-auto hidden rounded border border-dl-rule px-2 py-1 text-[12px] text-dl-muted hover:text-dl-text lg:block">
            {panelOpen ? "▸ " : "◂ "}{lang === "th" ? "ตัวตรวจ" : "Inspector"}
          </button>
          <label className="lg:hidden">
            <span className="sr-only">{lang === "th" ? "โหมด" : "Mode"}</span>
            <select value={mode} onChange={(e) => setMode(e.target.value as "agent" | "standard")} disabled={running}
              className="desk-focus desk-mono rounded border border-dl-rule bg-dl-ink px-2 py-1 text-[12px] text-dl-text">
              <option value="agent">{lang === "th" ? "เอเจนต์ (ลงมือจริง)" : "Agent"}</option>
              <option value="standard">{lang === "th" ? "แชต (ไม่ใช้เครื่องมือ)" : "Chat"}</option>
            </select>
          </label>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
          <div className="mx-auto flex max-w-[980px] flex-col gap-4 rounded-md border border-dl-rule bg-[#0a110d] p-4">
            {entries.length === 0 && deskMode === "simple" ? (
              <div className="grid gap-5 md:grid-cols-[auto_1fr]">
                <div className="flex flex-col items-start gap-3"><PixelMark mood={run.mood} /></div>
                <Welcome lang={lang as "th" | "en"} model={modelLabel} tools={toolInfo?.count} approvalsWaiting={overview.data?.approvals_pending}
                  onPick={(text) => { setInput(text); document.getElementById("desk-input")?.focus(); }} />
              </div>
            ) : (
              <Banner version={health.data?.version} model={modelLabel} tools={toolInfo} skills={overview.data?.skills}
                chain={chainLine} namespace={namespace} mood={run.mood} />
            )}

            {entries.length === 0 && deskMode === "advanced" ? (
              <p className="desk-mono text-[13px] text-dl-muted">
                {mode === "agent"
                  ? (lang === "th" ? "โหมดเอเจนต์ใช้เครื่องมือจริง ทุกการกระทำเสี่ยงผ่านด่าน FDIA และการเขียนไฟล์ต้องรอลายเซ็นของคุณ" : "Agent mode runs real tools. Every risky action passes the FDIA gate; file writes wait for your signed approval.")
                  : (lang === "th" ? "โหมดแชตคือการคุยกับโมเดลในเครื่อง ไม่ใช้เครื่องมือ" : "Chat mode is a conversation with the local model. It runs no tools.")}
              </p>
            ) : null}

            {entries.map((e, i) => (
              <div key={i}>
                {e.kind === "user" ? <p className="desk-mono text-[14px] text-dl-text"><span className="text-dl-leaf">› </span>{e.text}</p> : null}
                {e.kind === "plan" ? <PlanView plan={e.plan} /> : null}
                {e.kind === "step" ? <StepView step={e.step} approvalId={run.approvalId} /> : null}
                {e.kind === "answer" ? (
                  <div className="flex gap-3">
                    <span className="desk-mono select-none text-dl-rule">⋮</span>
                    <p className="desk-doc whitespace-pre-wrap break-words text-[14px] leading-relaxed text-dl-text">{e.text}</p>
                  </div>
                ) : null}
                {e.kind === "summary" ? <SummaryView summary={e.summary} fdia={e.fdia} seconds={e.seconds} /> : null}
                {e.kind === "error" ? <p role="alert" className="desk-mono text-[13px] text-dl-rust">✕ {e.text}</p> : null}
              </div>
            ))}

            <GuardSwitch lang={lang as "th" | "en"} disabled={mode !== "agent"} onChange={setGuard} />
            <form onSubmit={(ev) => { ev.preventDefault(); send(); }} className="desk-mono flex items-start gap-2 text-[14px]">
              <span className="pt-1 text-dl-leaf">›</span>
              <label htmlFor="desk-input" className="sr-only">{thai ? "ข้อความ" : "Message"}</label>
              <textarea id="desk-input" rows={1} value={input} disabled={running}
                onChange={(ev) => setInput(ev.target.value)}
                onKeyDown={(ev) => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); send(); } }}
                placeholder={running ? "" : lang === "th" ? "พิมพ์งานที่ต้องการ แล้วกด Enter" : "Type what you want done and press Enter"}
                className="desk-focus min-h-[1.75rem] flex-1 resize-none bg-transparent py-1 text-dl-text placeholder:text-dl-muted/60 focus:outline-none" />
              {running ? <span className="desk-cursor mt-1.5" aria-hidden /> : null}
            </form>
            <div ref={bottomRef} />
          </div>
        </div>

        <footer className="desk-mono flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-dl-rule bg-dl-panel px-6 py-2 text-[12px] text-dl-muted">
          <span className={apiUp ? "text-dl-leaf" : "text-dl-rust"}>●</span>
          {statusParts.map((p, i) => (
            <span key={i} className="flex items-center gap-3">
              {i > 0 ? <span className="text-dl-rule">|</span> : null}
              {p}
            </span>
          ))}
          {running ? (
            <button onClick={stop} className="desk-focus ml-auto rounded border border-dl-rust/60 px-2 py-0.5 text-dl-rust">{thai ? "หยุด" : "Stop"}</button>
          ) : null}
        </footer>
      </section>

      <aside aria-label={lang === "th" ? "รายละเอียดการทำงานและเซสชัน" : "Run details and sessions"} className={`hidden w-80 shrink-0 flex-col gap-5 overflow-y-auto border-l border-dl-rule bg-dl-panel p-4 ${panelOpen ? "lg:flex" : ""}`}>
        <div role="tablist" aria-label="Right panel" className="desk-mono flex overflow-hidden rounded border border-dl-rule text-[12px]">
          {(["run", "session"] as const).map((p) => (
            <button key={p} role="tab" aria-selected={panel === p} onClick={() => setPanel(p)}
              className={`desk-focus flex-1 px-3 py-1 ${panel === p ? "bg-dl-pine text-dl-text" : "text-dl-muted hover:text-dl-text"}`}>
              {p === "run" ? "Run" : "Session"}
            </button>
          ))}
        </div>
        {panel === "run" ? <Inspector run={run} running={running} elapsed={elapsed} /> : <>
        <div className="rounded-md border border-dl-rule p-3">
          <div className="desk-mono flex items-center justify-between text-[11px] text-dl-muted">
            <span>{t("models").toUpperCase()}</span>
            <span className={`rounded border px-1.5 ${apiUp ? "border-dl-leaf/60 text-dl-leaf" : "border-dl-rust/60 text-dl-rust"}`}>{apiUp ? "live" : "offline"}</span>
          </div>
          <p className="desk-mono mt-1.5 truncate text-[13px] text-dl-text" title={modelLabel}>{modelLabel ?? "-"}</p>
          <Link href="/llm" className="desk-focus desk-mono mt-1 inline-block text-[11px] text-dl-leaf underline underline-offset-2">change model</Link>
        </div>

        <label className="block rounded-md border border-dl-rule p-3">
          <span className="desk-mono text-[11px] text-dl-muted">MODE</span>
          <select value={mode} onChange={(e) => setMode(e.target.value as "agent" | "standard")} disabled={running}
            className="desk-focus desk-mono mt-1.5 w-full rounded border border-dl-rule bg-dl-ink px-2 py-1 text-[13px] text-dl-text">
            <option value="agent">{lang === "th" ? "เอเจนต์ (ควบคุมด้วยด่านความปลอดภัย ใช้เครื่องมือจริง)" : "Agent (governed, real tools)"}</option>
            <option value="standard">{lang === "th" ? "แชต (ไม่ใช้เครื่องมือ)" : "Chat (no tools)"}</option>
          </select>
        </label>

        <label className="block rounded-md border border-dl-rule p-3">
          <span className="desk-mono text-[11px] text-dl-muted">STEP BUDGET</span>
          <select value={budget} onChange={(e) => setBudget(Number(e.target.value))} disabled={running || mode !== "agent"}
            className="desk-focus desk-mono mt-1.5 w-full rounded border border-dl-rule bg-dl-ink px-2 py-1 text-[13px] text-dl-text">
            {[3, 5, 8, 12].map((n) => <option key={n} value={n}>{n} steps</option>)}
          </select>
          <span className="mt-1.5 block text-[11px] leading-snug text-dl-muted">ROUTE may lower it to 3 for a low-risk, narrow goal.</span>
        </label>

        <div>
          <div className="desk-mono mb-2 flex items-center justify-between text-[11px] text-dl-muted">
            <span>{t("sessions").toUpperCase()}</span>
            <button onClick={() => sessions.reload()} className="desk-focus hover:text-dl-text" aria-label="Refresh sessions">↻</button>
          </div>
          <button onClick={newChat} className="desk-focus desk-mono mb-3 w-full rounded border border-dl-fern px-3 py-1.5 text-[12px] text-dl-text hover:bg-dl-pine/50">
            + {t("new_chat")}
          </button>
          {sessions.data?.sessions.length ? (
            <ul className="space-y-1">
              {sessions.data.sessions.map((s: SessionSummary) => (
                <li key={s.id}>
                  <Link href={`/sessions?id=${s.id}`} className="desk-focus block rounded px-2 py-1.5 hover:bg-dl-pine/40">
                    <p className="truncate text-[12px] text-dl-text">{s.goal ?? s.namespace}</p>
                    <p className="desk-mono text-[10px] text-dl-muted">{describeReason(s.stopped_reason, lang).label} · {s.route ?? "-"}</p>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-center text-[12px] text-dl-muted">{sessions.error ? "-" : thai ? "ยังไม่มีเซสชัน" : "No sessions yet"}</p>
          )}
        </div>
        </>}
      </aside>
    </div>
  );
}
