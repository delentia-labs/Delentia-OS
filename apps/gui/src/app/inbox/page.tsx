"use client";

import Link from "next/link";
import { CalendarClock, CircleHelp, ListChecks, Loader2, OctagonPause, PenLine, Workflow } from "lucide-react";
import { useLang } from "@/components/desk/i18n";
import { ErrorNote, PageBody, PageHeader, fmtTime, useDeskData } from "@/components/desk/ui";
import { desk, type InboxItem } from "@/lib/desk-api";

// Round 120O (D1, criteria in research/DESK_INBOX_D1_CRITERIA_R120.md): one place that answers what needs you, what is running and what is waiting.
// It only reads. Every approval links to the Approvals page, where only a signature (your key or your device) decides; nothing here approves or refuses.

type Text = { en: string; th: string };
const INBOX_TEXT = {
  title: { en: "Waiting for you", th: "รอคุณ" },
  lead: {
    en: "Give the agent work, come back, and find here what needs your decision, what is running now and what is scheduled. Nothing on this page decides for you.",
    th: "มอบงานให้เอเจนต์ แล้วกลับมาดูที่นี่ว่าอะไรรอการตัดสินใจของคุณ อะไรกำลังทำงานอยู่ และอะไรตั้งเวลาไว้ หน้านี้ไม่ตัดสินใจแทนคุณ",
  },
  needs: { en: "Needs you", th: "ต้องการคุณ" },
  working: { en: "Working now", th: "กำลังทำงาน" },
  waiting: { en: "Waiting", th: "กำลังรอ" },
  plan: { en: "Plan to confirm", th: "แผนรอยืนยัน" },
  action: { en: "Action to sign", th: "งานรอลงชื่อ" },
  question: { en: "Question for you", th: "คำถามถึงคุณ" },
  job: { en: "Background job", th: "งานเบื้องหลัง" },
  task: { en: "Task in steps", th: "งานหลายขั้น" },
  schedule: { en: "Scheduled", th: "ตั้งเวลาไว้" },
  sign: { en: "Open to sign", th: "เปิดเพื่อลงชื่อ" },
  answer: { en: "Open to answer", th: "เปิดเพื่อตอบ" },
  open: { en: "Open", th: "เปิด" },
  steps: { en: "steps", th: "ขั้น" },
  signatures: { en: "signatures", th: "ลายเซ็น" },
  using: { en: "Now using", th: "กำลังใช้" },
  next: { en: "Next run", th: "รอบถัดไป" },
  since: { en: "Since", th: "ตั้งแต่" },
  read: { en: "Last read", th: "อ่านล่าสุด" },
  outside: { en: "read outside text", th: "อ่านข้อความจากภายนอก" },
  nothing_needs: { en: "Nothing needs you right now.", th: "ตอนนี้ไม่มีอะไรรอคุณ" },
  nothing_needs_lead: { en: "Give the agent something to do in the chat.", th: "สั่งงานเอเจนต์ได้ในหน้าแชท" },
  go_chat: { en: "Go to chat", th: "ไปที่แชท" },
  nothing_working: { en: "Nothing is running.", th: "ไม่มีงานที่กำลังทำ" },
  nothing_waiting: { en: "Nothing is scheduled or waiting.", th: "ไม่มีงานที่ตั้งเวลาหรือรออยู่" },
  paused: { en: "The agent is paused. Nothing new starts until it is resumed.", th: "เอเจนต์หยุดชั่วคราวอยู่ งานใหม่จะยังไม่เริ่มจนกว่าจะสั่งให้ทำต่อ" },
  paused_where: { en: "Resume on the Safety page", th: "สั่งให้ทำต่อได้ที่หน้า Safety" },
} satisfies Record<string, Text>;
type Key = keyof typeof INBOX_TEXT;

const KIND_ICON = { plan: ListChecks, action: PenLine, question: CircleHelp, job: Workflow, task: Workflow, schedule: CalendarClock } as const;

function useT() {
  const { lang } = useLang();
  return (k: Key) => INBOX_TEXT[k][lang === "th" ? "th" : "en"];
}

function ItemCard({ item }: { item: InboxItem }) {
  const T = useT();
  const Icon = KIND_ICON[item.kind] ?? Workflow;
  const needs = item.state === "needs_you";
  const working = item.state === "working";
  const headline = item.kind === "question" ? item.question : item.kind === "schedule" ? item.name || item.goal : item.goal;
  const cta = item.source_kind === "approval" ? T("sign") : item.source_kind === "question" ? T("answer") : T("open");
  const tone = needs ? "text-dl-amber bg-dl-amber/10 ring-dl-amber/30" : working ? "text-dl-leaf bg-dl-leaf/10 ring-dl-leaf/25" : "text-dl-muted bg-dl-panel2 ring-dl-rule";
  return (
    <li className="desk-surface group flex min-w-0 gap-4 rounded-card border border-dl-rule bg-dl-panel p-4 transition-colors hover:border-dl-fern">
      <span aria-hidden className={`grid h-10 w-10 shrink-0 place-items-center rounded-ctl ring-1 ${tone}`}>
        {working ? <Loader2 className="h-5 w-5 motion-safe:animate-spin" /> : <Icon className="h-5 w-5" />}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded-full px-2.5 py-0.5 text-[12px] font-medium ring-1 ${tone}`}>{T(item.kind as Key)}</span>
          {item.tool ? <span className="desk-mono truncate text-[12px] text-dl-muted">{item.tool}</span> : null}
          {item.tainted ? <span className="rounded-full px-2 py-0.5 text-[12px] text-dl-rust ring-1 ring-dl-rust/40">{T("outside")}</span> : null}
        </div>
        <p className="mt-2 break-words text-[15px] leading-relaxed text-dl-text">{headline || "-"}</p>
        <p className="desk-mono mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-dl-muted">
          {item.path ? <span className="break-all">{item.path}</span> : null}
          {item.plan_steps ? <span>{item.plan_steps} {T("steps")}</span> : null}
          {item.needs_signature && (item.signatures_required ?? 1) > 1 ? <span>{item.signatures_collected}/{item.signatures_required} {T("signatures")}</span> : null}
          {item.last_tool ? <span>{T("using")}: {item.last_tool}</span> : null}
          {item.steps_total ? <span>{item.steps_done}/{item.steps_total} {T("steps")}</span> : null}
          {item.schedule ? <span>{item.schedule}</span> : null}
          {item.next_run_at ? <span>{T("next")}: {fmtTime(item.next_run_at)}</span> : <span>{T("since")}: {fmtTime(item.since)}</span>}
        </p>
      </div>
      <Link href={item.href}
        className={`desk-focus self-center whitespace-nowrap rounded-full px-4 py-2 text-[13px] font-medium ${needs ? "bg-dl-text text-dl-ink hover:bg-white" : "border border-dl-rule text-dl-text hover:border-dl-fern"}`}>
        {cta}
      </Link>
    </li>
  );
}

function Group({ id, title, items, empty, accent }: { id: string; title: string; items: InboxItem[]; empty: React.ReactNode; accent: string }) {
  return (
    <section aria-labelledby={id} className="mt-8 first:mt-0">
      <h2 id={id} className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-dl-text">
        <span aria-hidden className={`h-2 w-2 rounded-full ${accent}`} />
        {title}
        <span className="desk-mono rounded-full bg-dl-panel2 px-2 py-px text-[12px] font-normal text-dl-muted">{items.length}</span>
      </h2>
      {items.length ? <ul className="grid gap-3">{items.map((i) => <ItemCard key={i.key} item={i} />)}</ul> : empty}
    </section>
  );
}

export default function InboxPage() {
  const T = useT();
  const box = useDeskData(() => desk.inbox(), [], 5000);
  const d = box.data;
  const quiet = (text: string) => <p className="rounded-card border border-dashed border-dl-rule px-5 py-4 text-sm text-dl-muted">{text}</p>;

  return (
    <>
      <PageHeader title={T("title")} lead={T("lead")}
        actions={d ? <span className="desk-mono text-[12px] text-dl-muted">{T("read")}: {fmtTime(d.generated_at)}</span> : null} />
      <PageBody>
        <div className="mx-auto max-w-4xl">
          {box.error ? <ErrorNote error={box.error} onRetry={box.reload} /> : null}
          {d?.paused ? (
            <div role="status" className="mb-6 flex flex-wrap items-center gap-3 rounded-card border border-dl-rust/50 bg-dl-rust/10 px-5 py-4 text-sm text-dl-text">
              <OctagonPause className="h-5 w-5 text-dl-rust" aria-hidden />
              <span className="flex-1">{T("paused")}{d.paused.reason ? ` (${d.paused.reason})` : ""}</span>
              <Link href="/safety" className="desk-focus rounded-full border border-dl-rule px-4 py-1.5 hover:border-dl-fern">{T("paused_where")}</Link>
            </div>
          ) : null}
          {!d && box.loading ? <p className="text-sm text-dl-muted">…</p> : null}
          {d ? (
            <>
              <Group id="inbox-needs" title={T("needs")} items={d.needs_you} accent="bg-dl-amber"
                empty={
                  <div className="desk-surface flex flex-wrap items-center gap-4 rounded-card border border-dl-rule bg-dl-panel px-5 py-5">
                    <div className="flex-1">
                      <p className="text-[15px] text-dl-text">{T("nothing_needs")}</p>
                      <p className="mt-1 text-sm text-dl-muted">{T("nothing_needs_lead")}</p>
                    </div>
                    <Link href="/chat" className="desk-focus rounded-full bg-dl-text px-4 py-2 text-[13px] font-medium text-dl-ink hover:bg-white">{T("go_chat")}</Link>
                  </div>
                } />
              <Group id="inbox-working" title={T("working")} items={d.working} accent="bg-dl-leaf" empty={quiet(T("nothing_working"))} />
              <Group id="inbox-waiting" title={T("waiting")} items={d.waiting} accent="bg-dl-muted" empty={quiet(T("nothing_waiting"))} />
            </>
          ) : null}
        </div>
      </PageBody>
    </>
  );
}
