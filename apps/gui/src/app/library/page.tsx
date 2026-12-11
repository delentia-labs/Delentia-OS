"use client";

import Link from "next/link";
import { useState } from "react";
import { FileText, FolderOpen } from "lucide-react";
import { useLang } from "@/components/desk/i18n";
import { ErrorNote, PageBody, PageHeader, useDeskData } from "@/components/desk/ui";
import { desk, type LibraryChange } from "@/lib/desk-api";

// Round 120O (D7c, criteria research/DESK_STATUS_D7_CRITERIA_R120.md): what the agent has made. Where each file came from (which run, and whether that run
// had read outside text before writing) is the point of this page. Read only: no content is shown and nothing is deleted; undoing stays on Checkpoints.

type Filter = "all" | "undo" | "outside" | "exchange";

function when(epoch: number, th: boolean) {
  return new Date(epoch * 1000).toLocaleString(th ? "th-TH-u-ca-gregory" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
}

function size(bytes: number) {
  return bytes < 1024 ? `${bytes} B` : bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function LibraryPage() {
  const { lang } = useLang();
  const th = lang === "th";
  const T = (en: string, thText: string) => (th ? thText : en);
  const data = useDeskData(() => desk.library(), [], 30000);
  const [filter, setFilter] = useState<Filter>("all");
  const v = data.data;

  const chips: { id: Filter; label: string; n: number }[] = v ? [
    { id: "all", label: T("All", "ทั้งหมด"), n: v.counts.changes + v.counts.exchange },
    { id: "undo", label: T("Can be undone", "ย้อนได้"), n: v.counts.can_undo },
    { id: "outside", label: T("After outside text", "หลังอ่านข้อความภายนอก"), n: v.counts.outside_text },
    { id: "exchange", label: T("Exchange folder", "โฟลเดอร์ exchange"), n: v.counts.exchange },
  ] : [];

  const changes: LibraryChange[] = !v ? [] : filter === "exchange" ? [] : v.changes.filter((c) =>
    filter === "undo" ? c.can_undo : filter === "outside" ? c.outside_text === "yes" : true);
  const files = !v || filter === "undo" || filter === "outside" ? [] : v.exchange.files;

  return (
    <>
      <PageHeader title={T("Library", "คลังไฟล์")}
        lead={T("Files the agent changed or saved, and where each came from. A file written after the run read outside text (a web page, an email, a file from someone else) is marked, so you know to check it.",
          "ไฟล์ที่เอเจนต์แก้หรือบันทึก และที่มาของแต่ละไฟล์ ไฟล์ที่เขียนหลังจากงานนั้นอ่านข้อความจากภายนอกแล้ว (หน้าเว็บ อีเมล ไฟล์จากคนอื่น) จะมีป้ายบอก เพื่อให้คุณรู้ว่าควรตรวจ")} />
      <PageBody>
        {data.error ? <ErrorNote error={data.error} onRetry={data.reload} /> : null}
        {v ? (
          <>
            <div role="group" aria-label={T("Show", "แสดง")} className="mb-5 flex flex-wrap gap-2">
              {chips.map((c) => (
                <button key={c.id} type="button" aria-pressed={filter === c.id} onClick={() => setFilter(c.id)}
                  className={`desk-focus rounded-full px-3 py-1 text-[13px] ring-1 ${filter === c.id ? "bg-dl-pine text-dl-text ring-dl-leaf" : "text-dl-muted ring-dl-rule hover:text-dl-text"}`}>
                  {c.label} <span className="desk-mono">{c.n}</span>
                </button>
              ))}
            </div>

            {filter !== "exchange" ? (
              <section aria-labelledby="lib-changes" className="mb-8">
                <h2 id="lib-changes" className="mb-3 text-[13px] text-dl-muted">{T("Files the agent changed", "ไฟล์ที่เอเจนต์แก้")}</h2>
                {changes.length ? (
                  <ul className="space-y-2">
                    {changes.map((c) => (
                      <li key={c.id} className="desk-surface flex min-w-0 flex-wrap items-start gap-3 rounded-card border border-dl-rule bg-dl-panel px-4 py-3">
                        <FileText aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-dl-muted" />
                        <div className="min-w-0 flex-1">
                          <p className="desk-mono break-all text-[13px] text-dl-text">{c.path}</p>
                          <p className="mt-0.5 text-[12px] text-dl-muted">
                            {c.created ? T("created", "สร้างใหม่") : T("changed", "แก้ไข")} · {when(c.at, th)}
                            {c.episode_id ? <> · {T("run", "งาน")} <span className="desk-mono">{c.episode_id.slice(0, 8)}</span></> : null}
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-1.5 text-[12px]">
                          {c.outside_text === "yes" ? (
                            <span title={c.outside_source ?? undefined} className="rounded-full px-2 py-0.5 text-dl-amber ring-1 ring-dl-amber/50">{T("written after outside text", "เขียนหลังอ่านข้อความภายนอก")}</span>
                          ) : c.outside_text === "not_recorded" ? (
                            <span className="rounded-full px-2 py-0.5 text-dl-muted ring-1 ring-dl-rule">{T("origin not recorded", "ไม่ได้บันทึกที่มา")}</span>
                          ) : null}
                          {c.undone ? <span className="rounded-full px-2 py-0.5 text-dl-muted ring-1 ring-dl-rule">{T("undone", "ย้อนแล้ว")}</span>
                            : c.can_undo ? <Link href="/checkpoints" className="desk-focus rounded-full px-2 py-0.5 text-dl-leaf ring-1 ring-dl-leaf/50 hover:bg-dl-pine">{T("can be undone", "ย้อนได้")}</Link> : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="rounded-card border border-dashed border-dl-rule p-5 text-[13px] text-dl-muted">
                    {filter === "all" ? T("The agent has not changed any file yet. Ask it in Chat to write a note.", "เอเจนต์ยังไม่ได้แก้ไฟล์ใด ลองสั่งในแชตให้เขียนโน้ต") : T("Nothing matches this filter.", "ไม่มีรายการตรงกับตัวกรองนี้")}
                  </p>
                )}
              </section>
            ) : null}

            {filter === "all" || filter === "exchange" ? (
              <section aria-labelledby="lib-exchange">
                <h2 id="lib-exchange" className="mb-1 text-[13px] text-dl-muted">{T("Exchange folder", "โฟลเดอร์ exchange")}</h2>
                {v.exchange.root ? <p className="desk-mono mb-3 break-all text-[12px] text-dl-muted">{v.exchange.root}</p> : null}
                {files.length ? (
                  <ul className="space-y-1.5">
                    {files.map((f) => (
                      <li key={f.path} className="flex min-w-0 items-center gap-3 rounded-ctl px-3 py-2 text-[13px] hover:bg-dl-pine/30">
                        <FolderOpen aria-hidden className="h-4 w-4 shrink-0 text-dl-muted" />
                        <span className="desk-mono min-w-0 flex-1 break-all text-dl-text">{f.path}</span>
                        <span className="desk-mono shrink-0 text-[12px] text-dl-muted">{size(f.bytes)} · {when(f.at, th)}</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="rounded-card border border-dashed border-dl-rule p-5 text-[13px] text-dl-muted">{T("The exchange folder is empty.", "โฟลเดอร์ exchange ว่างอยู่")}</p>}
              </section>
            ) : null}
          </>
        ) : null}
      </PageBody>
    </>
  );
}
