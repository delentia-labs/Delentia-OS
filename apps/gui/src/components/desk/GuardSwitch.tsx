"use client";

/**
 * Autonomy modes v0.1, Part C (research/AUTONOMY_MODES_V01_CRITERIA_R117.md): the Guard switch.
 *
 * C1 a two-segment radio group in the composer (one click; no dialog: strict only tightens, flow returns to the owner's own rules);
 * C2 the status chip text (guardChip) for the status line;
 * C3 "?" opens what runs on its own and what asks in each mode, read from /v1/desk/autonomy (the server's policies), not written here;
 * C4 a notice with Undo for 10 seconds after a switch;
 * C5 Alt+Shift+G toggles; arrow keys move inside the group; one tab stop;
 * C8 below lg: one button that opens a sheet with the two cards;
 * C9 no new colour tokens: strict = pine fill + shield + label, flow = outline + label; amber and rust keep their meanings;
 * C10 disabled with "-" when the API cannot be reached; the mode is never kept only in the browser.
 */
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { desk, type AutonomyState, type GuardMode } from "@/lib/desk-api";
import { useDeskData } from "./ui";

const SHIELD = "⛨";
const WAVE = "~";

export function guardLabel(mode: GuardMode | undefined, th: boolean): string {
  if (!mode) return "-";
  if (mode === "strict") return th ? "เข้มงวด" : "Strict";
  return th ? "ลื่นไหล" : "Flow";
}

/** C2: the text the status line shows. */
export function guardChip(mode: GuardMode | undefined, th: boolean): string {
  return `${mode === "strict" ? SHIELD : WAVE} ${th ? "การคุม" : "Guard"}: ${guardLabel(mode, th)}`;
}

function blurb(mode: GuardMode, th: boolean): string {
  if (mode === "strict") return th ? "ทุกการเขียนหรือรันคำสั่งขออนุมัติทีละครั้ง อาจถามบ่อยขึ้น เหมาะกับงานไฟล์แปลกหน้า" : "Every write or command asks, one at a time. It may ask more often; for unfamiliar files.";
  return th ? "ทำงานในโปรเจกต์ได้คล่อง ถามเมื่อเขียนไฟล์ รันคำสั่งที่ไม่ใช่การดู ออกเน็ต หรือหลังอ่านข้อมูลภายนอก" : "Works freely in the project; asks before writing, running anything but an inspection, reaching out, or after reading outside text.";
}

function GuardCards({ state, th, onPick, busy }: { state: AutonomyState; th: boolean; onPick: (m: GuardMode) => void; busy: boolean }) {
  return (
    <div role="radiogroup" aria-label={th ? "การคุม" : "Guard"} className="grid gap-2 sm:grid-cols-2">
      {(["flow", "strict"] as const).map((m) => {
        const on = state.mode === m;
        return (
          <button key={m} type="button" role="radio" aria-checked={on} disabled={busy} onClick={() => onPick(m)}
            className={`desk-focus rounded border p-3 text-left text-[13px] ${on ? "border-dl-leaf bg-dl-pine text-dl-text" : "border-dl-rule text-dl-muted hover:text-dl-text"}`}>
            <span className="desk-mono block text-[13px]">{m === "strict" ? SHIELD : WAVE} {guardLabel(m, th)}{m === "flow" ? (th ? " (ค่าเริ่มต้น)" : " (default)") : ""}</span>
            <span className="mt-1 block leading-relaxed">{blurb(m, th)}</span>
            <span className="mt-1 block text-[12px]">{th ? "ถามก่อน" : "Asks first"}: {state.modes[m].asks.length} · {th ? "ทำเองได้" : "On its own"}: {state.modes[m].own.length}</span>
          </button>
        );
      })}
    </div>
  );
}

export function GuardSwitch({ lang, disabled = false, onChange }: { lang: "th" | "en"; disabled?: boolean; onChange?: (mode: GuardMode | undefined) => void }) {
  const th = lang === "th";
  const data = useDeskData(() => desk.autonomy(), [], 30000);
  const [state, setState] = useState<AutonomyState | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ text: string; undo: GuardMode } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [explain, setExplain] = useState(false);
  const [sheet, setSheet] = useState(false);
  const timer = useRef<number | null>(null);
  const current = state ?? data.data;
  const unreachable = !!data.error && !current;

  useEffect(() => { onChange?.(current?.mode); }, [current?.mode, onChange]);

  const pick = useCallback(async (mode: GuardMode, fromUndo = false) => {
    if (!current || busy || disabled || mode === current.mode) return;
    const before = current.mode;
    setBusy(true);
    setProblem(null);
    try {
      const next = await desk.setAutonomy(mode);
      setState(next);
      if (!fromUndo) {
        const text = mode === "strict"
          ? (th ? "เข้มงวดแล้ว: มีผลตั้งแต่คำสั่งถัดไป" : "Strict: applies from the next action")
          : (th ? "ลื่นไหล: มีผลตั้งแต่คำขอถัดไป งานที่กำลังทำยังเข้มงวดจนจบ" : "Flow from your next request; a running one stays strict");
        setNotice({ text, undo: before });
        if (timer.current) window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setNotice(null), 10000);
      } else {
        setNotice(null);
      }
    } catch (err) {
      setProblem(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [current, busy, disabled, th]);

  useEffect(() => {
    // C5: Alt+Shift+G toggles from anywhere in the chat; no browser or screen-reader key is taken.
    const onKey = (ev: KeyboardEvent) => {
      if (ev.altKey && ev.shiftKey && ev.key.toLowerCase() === "g" && current) {
        ev.preventDefault();
        void pick(current.mode === "strict" ? "flow" : "strict");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [current, pick]);

  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);

  const onArrow = (ev: React.KeyboardEvent<HTMLDivElement>) => {
    if (!current) return;
    if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(ev.key)) {
      ev.preventDefault();
      void pick(current.mode === "strict" ? "flow" : "strict");
    }
  };

  const off = disabled || unreachable || !current;
  return (
    <div className="desk-mono text-[12px]">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-dl-muted">{th ? "การคุม" : "Guard"}</span>
        {/* C1, lg and up: the segmented control */}
        <div role="radiogroup" aria-label={th ? "การคุม" : "Guard"} aria-keyshortcuts="Alt+Shift+G" onKeyDown={onArrow}
          title={th ? "สลับด้วย Alt+Shift+G" : "Toggle with Alt+Shift+G"} className="hidden overflow-hidden rounded border border-dl-rule lg:inline-flex">
          {(["flow", "strict"] as const).map((m) => {
            const on = current?.mode === m;
            return (
              <button key={m} type="button" role="radio" aria-checked={on} tabIndex={on || !current ? 0 : -1} disabled={off || busy}
                onClick={() => void pick(m)}
                className={`desk-focus px-2.5 py-1 ${on ? "bg-dl-pine text-dl-text" : "text-dl-muted hover:text-dl-text"} disabled:opacity-60`}>
                {m === "strict" ? SHIELD : WAVE} {guardLabel(m, th)}
              </button>
            );
          })}
        </div>
        {/* C8, below lg: one button that opens the cards */}
        <button type="button" onClick={() => setSheet((v) => !v)} aria-expanded={sheet} disabled={off}
          className="desk-focus rounded border border-dl-rule px-2.5 py-1 text-dl-text disabled:opacity-60 lg:hidden">
          {current ? guardChip(current.mode, th) : "-"}
        </button>
        <button type="button" onClick={() => setExplain((v) => !v)} aria-expanded={explain} aria-label={th ? "การคุมคืออะไร" : "What does Guard mean?"}
          className="desk-focus min-h-6 min-w-6 rounded border border-dl-rule px-1.5 py-0.5 text-dl-muted hover:text-dl-text">?</button>
        {disabled ? <span className="text-dl-muted">{th ? "ใช้กับโหมดเอเจนต์" : "applies in Agent mode"}</span> : null}
        {unreachable ? <span className="text-dl-muted">-</span> : null}
      </div>

      {notice ? (
        <p role="status" className="mt-1 flex flex-wrap items-center gap-2 text-dl-muted">
          {notice.text}
          <button type="button" onClick={() => void pick(notice.undo, true)} className="desk-focus underline">{th ? "เลิกทำ" : "Undo"}</button>
        </p>
      ) : null}
      {problem ? <p role="alert" className="mt-1 text-dl-rust">{problem}</p> : null}

      {sheet && current ? (
        <div className="mt-2 lg:hidden"><GuardCards state={current} th={th} busy={busy} onPick={(m) => { void pick(m); setSheet(false); }} /></div>
      ) : null}

      {explain && current ? (
        <div className="mt-2 rounded border border-dl-rule bg-dl-panel p-3 text-[12px] leading-relaxed">
          <p className="text-dl-text">{th ? "ทั้งสองโหมด: อ่านข้อมูลภายนอกแล้ว ทุกการกระทำที่มีผลต้องมีลายเซ็นเสมอ" : `In both modes: ${current.both_modes}.`}</p>
          {current.mode === "strict" && !current.jury_configured ? (
            <p className="mt-1 text-dl-muted">{th ? "ไม่ได้ตั้ง jury: ใช้ลายเซ็นอย่างเดียว" : "No jury configured: signature only."}</p>
          ) : null}
          {(() => {
            const added = current.modes.strict.asks.filter((t) => !current.modes.flow.asks.includes(t));
            return (
              <p className="mt-2 text-dl-text">
                {SHIELD} {th ? "เข้มงวดถามเพิ่มจากลื่นไหล" : "Strict also asks for"}: {added.length ? added.map((t) => t.replace(/^delentia_/, "")).join(", ") : "-"}
                {th ? " (รวมคำสั่งดูอย่างเดียวเช่น git status) และไม่ใช้การอนุมัติทั้งแผนหรือการแก้ไฟล์เล็กอัตโนมัติ" : " (including inspection commands such as git status); plan-first approval and small-edit autorun do not apply"}
              </p>
            );
          })()}
          <details className="mt-2">
            <summary className="desk-focus cursor-pointer text-dl-muted">{th ? "ดูรายการทั้งหมด" : "Show every tool"}</summary>
            <div className="mt-2 grid gap-3 sm:grid-cols-2">
              {(["flow", "strict"] as const).map((m) => (
                <div key={m}>
                  <p className="text-dl-text">{m === "strict" ? SHIELD : WAVE} {guardLabel(m, th)}</p>
                  <p className="mt-1 text-dl-muted">{th ? "ถามก่อน" : "Asks first"}:</p>
                  <ul className="ml-3 list-disc text-dl-muted">{current.modes[m].asks.map((t) => <li key={t}>{t.replace(/^delentia_/, "")}</li>)}</ul>
                  {current.modes[m].never.length ? (
                    <>
                      <p className="mt-1 text-dl-muted">{th ? "ไม่อนุญาต" : "Never"}:</p>
                      <ul className="ml-3 list-disc text-dl-muted">{current.modes[m].never.map((t) => <li key={t}>{t.replace(/^delentia_/, "")}</li>)}</ul>
                    </>
                  ) : null}
                </div>
              ))}
            </div>
          </details>
          <p className="mt-2"><Link className="underline" href="/fdia">{th ? "กฎทั้งหมดอยู่ที่หน้า FDIA" : "All rules: the FDIA page"}</Link></p>
        </div>
      ) : null}
    </div>
  );
}

/** C6: the settings cards (the default for this person). */
export function GuardSettings({ lang }: { lang: "th" | "en" }) {
  const th = lang === "th";
  const data = useDeskData(() => desk.autonomy(), []);
  const [state, setState] = useState<AutonomyState | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const current = state ?? data.data;
  if (data.error && !current) return <p className="text-sm text-dl-muted">-</p>;
  if (!current) return <p className="text-sm text-dl-muted">…</p>;
  const pick = async (m: GuardMode) => {
    if (m === current.mode) return;
    setBusy(true);
    setProblem(null);
    try { setState(await desk.setAutonomy(m)); } catch (err) { setProblem(err instanceof Error ? err.message : String(err)); } finally { setBusy(false); }
  };
  const when = current.at ? new Date(current.at * 1000).toLocaleString() : "-";
  return (
    <div className="space-y-2">
      <GuardCards state={current} th={th} busy={busy} onPick={(m) => void pick(m)} />
      <p className="desk-mono text-[12px] text-dl-muted">{th ? "ตั้งโดย" : "Set by"}: {current.set_by ?? "-"} · {th ? "จาก" : "from"}: {current.source ?? "-"} · {when}</p>
      {problem ? <p role="alert" className="text-[13px] text-dl-rust">{problem}</p> : null}
    </div>
  );
}
