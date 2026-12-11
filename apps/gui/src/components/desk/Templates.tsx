"use client";

import { useLang } from "./i18n";
import { ErrorNote, useDeskData } from "./ui";
import { desk, type TemplateGate, type TemplateView } from "@/lib/desk-api";

// Round 120O (D7b, criteria research/DESK_STATUS_D7_CRITERIA_R120.md): templates for recurring jobs. Each step shows the gate it meets under the policy in force
// NOW (computed by the server, not written here). "Use this template" fills in the form below and creates nothing.

const GATE: Record<TemplateGate, { en: string; th: string; tone: string }> = {
  runs: { en: "runs", th: "ทำเองได้", tone: "text-dl-text ring-dl-rule" },
  asks: { en: "asks you to sign", th: "รอคุณลงชื่อ", tone: "text-dl-amber ring-dl-amber/50" },
  plan_first: { en: "part of a plan you sign", th: "รวมในแผนที่คุณลงชื่อ", tone: "text-dl-leaf ring-dl-leaf/50" },
  refused: { en: "refused by your rules", th: "กฎของคุณปฏิเสธ", tone: "text-dl-rust ring-dl-rust/50" },
};

// Short names for the steps the templates use; an unknown tool shows its own name.
const STEP: Record<string, { en: string; th: string }> = {
  delentia_search_repo_files: { en: "Search your files", th: "ค้นไฟล์ของคุณ" },
  delentia_read_repo_file: { en: "Read a file", th: "อ่านไฟล์" },
  delentia_write_repo_file: { en: "Write a file", th: "เขียนไฟล์" },
  delentia_web_search: { en: "Search the web", th: "ค้นเว็บ" },
  delentia_crawl_url: { en: "Read a web page", th: "อ่านหน้าเว็บ" },
  delentia_save_exchange_file: { en: "Save to the exchange folder", th: "บันทึกลงโฟลเดอร์ exchange" },
  delentia_run_sandboxed_command: { en: "Run a command", th: "รันคำสั่ง" },
  delentia_query_audit_log: { en: "Read the audit log", th: "อ่านบันทึกตรวจสอบ" },
  delentia_search_sessions: { en: "Search past sessions", th: "ค้นเซสชันที่ผ่านมา" },
  delentia_recall: { en: "Recall what you told it", th: "ทบทวนสิ่งที่คุณเคยบอก" },
};

type Template = TemplateView["templates"][number];

export function TemplateGallery({ onUse }: { onUse: (t: { goal: string; schedule: string; name: string }) => void }) {
  const { lang } = useLang();
  const th = lang === "th";
  const L = (p: { en: string; th: string }) => (th ? p.th : p.en);
  const data = useDeskData(() => desk.templates(), [], 60000);
  if (data.error) return <ErrorNote error={data.error} onRetry={data.reload} />;
  if (!data.data) return <p className="text-[13px] text-dl-muted">…</p>;
  const v = data.data;
  return (
    <div>
      <p className="text-[13px] leading-relaxed text-dl-muted">
        {th ? "เริ่มจากแบบที่มีให้ได้ ป้ายของแต่ละขั้นคำนวณจากกฎของคุณตอนนี้ " : "Start from one of these. The label on each step is worked out from your rules as they are now "}
        ({th ? "ที่มา" : "source"}: <span className="desk-mono">{v.policy_source}</span>{v.autonomy_mode ? <>, {th ? "โหมด" : "mode"} <span className="desk-mono">{v.autonomy_mode}</span></> : null}).
        {th ? " ครั้งแรกที่รัน ประตูข้อมูล (D/I) อาจถามคุณเพิ่ม เพราะยังไม่มีประวัติของงานนี้" : " The first run of a new job may also ask you, because the data gate (D/I) has no history for it yet."}
      </p>
      {v.policy_error ? <p role="alert" className="mt-2 text-[13px] text-dl-rust">{th ? "อ่านไฟล์กฎไม่ได้ ทุกขั้นจึงถูกปฏิเสธ:" : "Your policy file cannot be read, so every step is refused:"} <span className="desk-mono">{v.policy_error}</span></p> : null}
      <ul className="mt-3 grid grid-cols-[repeat(auto-fit,minmax(min(100%,300px),1fr))] gap-3">
        {v.templates.map((t: Template) => (
          <li key={t.id} className="desk-surface flex min-w-0 flex-col rounded-card border border-dl-rule bg-dl-ink/40 p-4">
            <h3 className="text-[14px] font-medium text-dl-text">{L(t.title)}</h3>
            <p className="desk-mono mt-0.5 text-[12px] text-dl-muted">{L(t.schedule)}</p>
            <p className="mt-2 text-[13px] leading-relaxed text-dl-text">{L(t.goal)}</p>
            <ol className="mt-3 space-y-1.5" aria-label={th ? "ขั้นตอนและสิ่งที่กฎของคุณจะทำ" : "Steps and what your rules will do"}>
              {t.steps.map((s, i) => (
                <li key={`${s.tool}-${i}`} className="flex flex-wrap items-center justify-between gap-2 text-[13px]">
                  <span className="min-w-0 text-dl-text">{STEP[s.tool] ? L(STEP[s.tool]) : <span className="desk-mono">{s.tool}</span>}</span>
                  <span className={`rounded-full px-2 py-px text-[12px] ring-1 ${GATE[s.gate].tone}`}>{L(GATE[s.gate])}</span>
                </li>
              ))}
            </ol>
            <div className="mt-auto pt-4">
              <button type="button" onClick={() => onUse({ goal: L(t.goal), schedule: L(t.schedule), name: L(t.title).slice(0, 60) })}
                className="desk-focus rounded-full border border-dl-leaf px-3 py-1.5 text-[13px] text-dl-leaf hover:bg-dl-pine">
                {th ? "ใช้แบบนี้ (กรอกลงฟอร์ม)" : "Use this template (fills the form)"}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
