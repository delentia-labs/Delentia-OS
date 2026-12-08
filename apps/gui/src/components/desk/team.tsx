"use client";

import { useEffect, useRef } from "react";
import { Badge } from "./ui";

/** Round 120: a part of the Desk that is designed and shown, but whose inside is not built yet. Always says so in words, not only by colour. */
export function ComingSoon({ lang, detail }: { lang: "th" | "en"; detail?: string }) {
  return (
    <Badge tone="amber" title={detail}>
      <span aria-hidden="true">◷</span>
      {lang === "th" ? "กำลังมา" : "Coming soon"}
    </Badge>
  );
}

export function WorksToday({ lang }: { lang: "th" | "en" }) {
  return <Badge tone="leaf"><span aria-hidden="true">●</span>{lang === "th" ? "ใช้ได้วันนี้" : "Works today"}</Badge>;
}

export const TEAM_NOTICE_KEY = "delentia.team.notice.v1";

/**
 * The notice a person sees once when JITNA Team is switched on (the `team` starter is enabled automatically when a team is created,
 * the Architect's decision of 2026-12-08). `preview` is true when it is opened from the page before the team exists: it then says so.
 */
export function TeamEnabledNotice({ lang, open, preview, onClose }: { lang: "th" | "en"; open: boolean; preview: boolean; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  const th = lang === "th";
  const points = th
    ? [
        "สมาชิกทีมเขียนงานได้เต็มที่ แต่เฉพาะในพื้นที่ (git worktree) ของตัวเอง",
        "ไม่มีสิ่งใดจากพื้นที่นั้นเข้าสู่งานของคุณเอง: การรวมงานต้องผ่านกฎของคุณ (A) และลายเซ็นของคุณครั้งเดียวบนการเปลี่ยนแปลงที่รวมแล้ว",
        "สมาชิกที่อ่านข้อความจากภายนอก งานของเขาต้องลงนามเสมอ ไม่มีข้อยกเว้น",
        "คำสั่ง shell ของสมาชิกยังต้องลงนามทุกครั้ง จนกว่าการรันแบบแยกจะพร้อม",
        "ปิดทีมได้ทุกเมื่อในหน้า FDIA (การปิดคือการแก้นโยบาย และถูกบันทึกไว้)",
      ]
    : [
        "Members write freely, but only in their own space (a git worktree).",
        "Nothing from there reaches your work on its own: bringing it in needs your rules (A) and one signature from you over the combined changes.",
        "A member that read outside text always needs your signature, with no exception.",
        "Members' shell commands still need a signature each time, until isolated runs are ready.",
        "You can switch the team off at any time on the FDIA page (that is a policy change, and it is recorded).",
      ];
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-labelledby="team-notice-title" onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-md border border-dl-fern bg-dl-panel shadow-2xl">
        <div className="flex items-center justify-between gap-3 border-b border-dl-rule px-5 py-3">
          <h2 id="team-notice-title" className="desk-mono text-[15px] font-semibold text-dl-text">
            {th ? "JITNA Team เปิดใช้งานแล้ว" : "JITNA Team is on"}
          </h2>
          {preview ? <Badge tone="amber">{th ? "ตัวอย่าง" : "Preview"}</Badge> : <Badge tone="leaf">{th ? "เปิดแล้ว" : "On"}</Badge>}
        </div>
        <div className="px-5 py-4">
          {preview ? (
            <p role="note" className="mb-3 rounded border border-dl-amber/50 bg-dl-amber/10 px-3 py-2 text-[13px] text-dl-amber">
              {th ? "นี่คือตัวอย่างของการแจ้งเตือนที่คุณจะเห็นเมื่อสร้างทีมครั้งแรก ทีมยังไม่ได้เปิดจริง (กำลังพัฒนา)"
                  : "This is a preview of the notice you will see when you create your first team. The team is not on yet (being built)."}
            </p>
          ) : null}
          <p className="text-sm leading-relaxed text-dl-text">
            {th ? "เมื่อคุณสร้างทีม ระบบเปิดกฎของทีม (starter `team`) ให้อัตโนมัติ ความหมายคือ:" : "Creating a team switched on the team rules (the `team` starter). What that means:"}
          </p>
          <ul className="mt-3 space-y-2">
            {points.map((p) => (
              <li key={p} className="flex gap-2 text-[13px] leading-relaxed text-dl-text">
                <span aria-hidden="true" className="mt-[3px] text-dl-leaf">▸</span><span>{p}</span>
              </li>
            ))}
          </ul>
          <p className="mt-4 desk-doc text-[13px] italic text-dl-muted">
            AI may propose the future. The Architect governs what is allowed to become reality.
          </p>
        </div>
        <div className="flex justify-end gap-2 border-t border-dl-rule px-5 py-3">
          <a href="/fdia" className="desk-focus desk-mono rounded border border-dl-rule px-3 py-1.5 text-xs text-dl-muted hover:text-dl-text">
            {th ? "ดูกฎของทีม" : "See the team rules"}
          </a>
          <button ref={closeRef} type="button" onClick={onClose}
            className="desk-focus desk-mono rounded border border-dl-fern bg-dl-pine/60 px-3 py-1.5 text-xs text-dl-text hover:bg-dl-pine">
            {th ? "เข้าใจแล้ว" : "Got it"}
          </button>
        </div>
      </div>
    </div>
  );
}
