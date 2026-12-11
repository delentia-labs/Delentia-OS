"use client";

import Link from "next/link";
import { useLang } from "./i18n";
import { useDeskData } from "./ui";
import { desk } from "@/lib/desk-api";

// Round 120O (D7a, criteria research/DESK_STATUS_D7_CRITERIA_R120.md): six small tiles at the top of Status. Every number is a count the API returned;
// a tile whose source failed says so and never shows zero in its place.

type T = (en: string, th: string) => string;

function Tile({ title, href, children, error, T }: { title: string; href?: string; children: React.ReactNode; error?: string | null; T: T }) {
  const body = error ? <p className="text-[13px] text-dl-amber">{T("Could not read this.", "อ่านข้อมูลส่วนนี้ไม่ได้")}</p> : children;
  return (
    <section className="desk-surface min-w-0 rounded-card border border-dl-rule bg-dl-panel p-4">
      <h2 className="text-[13px] text-dl-muted">{href ? <Link href={href} className="desk-focus hover:text-dl-leaf">{title}</Link> : title}</h2>
      <div className="mt-2">{body}</div>
    </section>
  );
}

function Big({ n, tone = "text-dl-text" }: { n: number | string; tone?: string }) {
  return <p className={`desk-mono text-[26px] leading-none ${tone}`}>{n}</p>;
}

function Line({ n, label, tone = "text-dl-text" }: { n: number; label: string; tone?: string }) {
  return (
    <li className="flex items-baseline justify-between gap-3 text-[13px]">
      <span className="text-dl-muted">{label}</span>
      <span className={`desk-mono ${n > 0 ? tone : "text-dl-muted"}`}>{n}</span>
    </li>
  );
}

export function StatusWidgets() {
  const { lang } = useLang();
  const T: T = (en, th) => (lang === "th" ? th : en);
  const inbox = useDeskData(() => desk.inbox(), [], 15000);
  const today = useDeskData(() => desk.today(), [], 30000);
  const audit = useDeskData(() => desk.audit(), [], 60000);
  const channels = useDeskData(() => desk.channels(), [], 60000);
  const d = today.data;
  const usd = d?.spend.cost_usd ?? 0;
  const cap = d?.limits.daily_usd ?? null;
  const pct = cap && cap > 0 ? Math.min(100, Math.round((usd / cap) * 100)) : null;
  const running = channels.data?.channels.filter((c) => c.running).length ?? 0;

  return (
    <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3" aria-label={T("Today at a glance", "ภาพรวมวันนี้")} role="region">
      <Tile T={T} title={T("Waiting for you", "รอคุณ")} href="/inbox" error={inbox.error}>
        <Big n={inbox.data?.counts.needs_you ?? "…"} tone={(inbox.data?.counts.needs_you ?? 0) > 0 ? "text-dl-amber" : "text-dl-text"} />
        <p className="mt-2 text-[13px] text-dl-muted">
          {inbox.data ? T(`${inbox.data.counts.working} working · ${inbox.data.counts.waiting} scheduled`, `กำลังทำ ${inbox.data.counts.working} · ตั้งเวลาไว้ ${inbox.data.counts.waiting}`) : ""}
        </p>
      </Tile>

      <Tile T={T} title={T("Runs, last 24 hours", "งานใน 24 ชั่วโมง")} href="/sessions" error={today.error}>
        <Big n={d?.runs.total ?? "…"} />
        {d ? (
          <ul className="mt-2 space-y-0.5">
            <Line n={d.runs.finished} label={T("finished", "เสร็จ")} tone="text-dl-leaf" />
            <Line n={d.runs.waiting} label={T("waiting for you", "รอคุณ")} tone="text-dl-amber" />
            <Line n={d.runs.stopped_by_rules} label={T("stopped by your rules", "กฎของคุณหยุดไว้")} />
            <Line n={d.runs.did_not_finish} label={T("did not finish", "ไม่จบ")} tone="text-dl-rust" />
          </ul>
        ) : null}
      </Tile>

      <Tile T={T} title={T("Your rules at work", "กฎของคุณทำงาน")} href="/governance" error={today.error}>
        <Big n={d?.gate.judged ?? "…"} />
        <p className="mt-1 text-[13px] text-dl-muted">{T("tool calls judged", "การเรียกเครื่องมือที่ถูกตัดสิน")}</p>
        {d ? (
          <ul className="mt-2 space-y-0.5">
            <Line n={d.gate.refused} label={T("refused", "ปฏิเสธ")} tone="text-dl-rust" />
            <Line n={d.gate.signatures_requested} label={T("signatures asked for", "ขอให้ลงชื่อ")} tone="text-dl-amber" />
          </ul>
        ) : null}
      </Tile>

      <Tile T={T} title={T("Spend, last 24 hours", "ค่าใช้จ่าย 24 ชั่วโมง")} href="/usage" error={today.error}>
        <Big n={d ? `$${usd.toFixed(usd < 1 ? 4 : 2)}` : "…"} />
        <p className="mt-1 text-[13px] text-dl-muted">{T("estimate at list price", "ประมาณจากราคาตามรายการ")}</p>
        {d ? (
          pct !== null ? (
            <div className="mt-3">
              <div role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={T("Share of the daily limit", "สัดส่วนของเพดานรายวัน")} className="h-1.5 overflow-hidden rounded-full bg-dl-ink">
                <div className={`h-full ${pct >= 90 ? "bg-dl-rust" : pct >= 70 ? "bg-dl-amber" : "bg-dl-leaf"}`} style={{ width: `${pct}%` }} />
              </div>
              <p className="desk-mono mt-1 text-[12px] text-dl-muted">{pct}% {T("of", "ของ")} ${cap!.toFixed(2)}</p>
            </div>
          ) : <p className="mt-2 text-[12px] text-dl-muted">{T("No daily limit is set.", "ยังไม่ได้ตั้งเพดานรายวัน")} <Link href="/safety" className="desk-focus text-dl-leaf underline">{T("Set one", "ตั้งเพดาน")}</Link></p>
        ) : null}
      </Tile>

      <Tile T={T} title={T("The record", "บันทึก")} href="/audit" error={audit.error}>
        {audit.data ? (
          <>
            <Big n={audit.data.chain.ok ? T("Intact", "สมบูรณ์") : T("Damaged", "เสียหาย")} tone={audit.data.chain.ok ? "text-dl-leaf" : "text-dl-rust"} />
            <ul className="mt-2 space-y-0.5">
              <Line n={audit.data.chain.signed_rows} label={T("rows signed", "แถวที่ลงนาม")} />
            </ul>
            <p className="mt-1 text-[13px] text-dl-muted">{audit.data.anchor.configured ? T("Outside witness on", "พยานภายนอกเปิด") : T("Outside witness off", "พยานภายนอกปิด")}</p>
          </>
        ) : <Big n="…" />}
      </Tile>

      <Tile T={T} title={T("Channels", "ช่องทาง")} href="/channels" error={channels.error}>
        <Big n={channels.data ? running : "…"} />
        <p className="mt-1 text-[13px] text-dl-muted">{channels.data ? T(`running of ${channels.data.channels.length}`, `ทำงานอยู่ จาก ${channels.data.channels.length}`) : ""}</p>
      </Tile>
    </div>
  );
}
