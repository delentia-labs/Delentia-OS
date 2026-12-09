"use client";

import Link from "next/link";
import { FileText, FolderInput, Image as ImageIcon, Mail } from "lucide-react";
import { useLang } from "./i18n";
import type { WorkProduct } from "@/lib/run-state";

// Round 120O (D4, research/DESK_PRODUCTS_D4_CRITERIA_R120.md): a file or message the agent made or proposed, as a card in the conversation.
// It shows names, sizes and states only. What is signed is shown on the Approvals page, where the exact arguments are.

const ICON = { file: FileText, exchange: FolderInput, message: Mail, media: ImageIcon } as const;

const T = {
  file: { en: "File", th: "ไฟล์" },
  exchange: { en: "Shared folder", th: "โฟลเดอร์ส่งต่อ" },
  message: { en: "Email", th: "อีเมล" },
  media: { en: "Media", th: "สื่อ" },
  proposed: { en: "Waiting for your signature", th: "รอคุณลงชื่อ" },
  written: { en: "Written", th: "เขียนแล้ว" },
  sent: { en: "Sent", th: "ส่งแล้ว" },
  sign: { en: "Open to sign", th: "เปิดเพื่อลงชื่อ" },
  undo: { en: "Can be undone", th: "ย้อนกลับได้" },
  chars: { en: "characters", th: "ตัวอักษร" },
  bytes: { en: "bytes", th: "ไบต์" },
  lines: { en: "lines", th: "บรรทัด" },
  to: { en: "To", th: "ถึง" },
} as const;

export function WorkProductCard({ product, approvalId }: { product: WorkProduct; approvalId?: string | null }) {
  const { lang } = useLang();
  const L = (k: keyof typeof T) => T[k][lang === "th" ? "th" : "en"];
  const Icon = ICON[product.kind] ?? FileText;
  const proposed = product.state === "proposed";
  const tone = proposed ? "text-dl-amber bg-dl-amber/10 ring-dl-amber/30" : "text-dl-leaf bg-dl-leaf/10 ring-dl-leaf/25";
  const title = product.kind === "message" ? product.subject || "-" : product.path || "-";
  const facts: string[] = [];
  if (typeof product.chars === "number") facts.push(`${product.chars.toLocaleString()} ${L("chars")}`);
  if (typeof product.bytes === "number") facts.push(`${product.bytes.toLocaleString()} ${L("bytes")}`);
  if (typeof product.lines_removed === "number" && typeof product.lines_added === "number") facts.push(`−${product.lines_removed} +${product.lines_added} ${L("lines")}`);
  if (product.to?.length) facts.push(`${L("to")} ${product.to.join(", ")}`);

  return (
    <div className="desk-surface mt-2 flex min-w-0 items-center gap-3 rounded-card border border-dl-rule bg-dl-panel p-3 font-sans">
      <span aria-hidden className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ring-1 ${tone}`}><Icon className="h-[18px] w-[18px]" /></span>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-2 text-[12px]">
          <span className="text-dl-muted">{L(product.kind)}</span>
          <span className={`rounded-full px-2 py-px ring-1 ${tone}`}>{L(product.state)}</span>
        </p>
        <p className="desk-mono mt-1 break-all text-[13px] text-dl-text">{title}</p>
        {facts.length ? <p className="desk-mono mt-0.5 break-words text-[12px] text-dl-muted">{facts.join(" · ")}</p> : null}
      </div>
      {proposed ? (
        <Link href={approvalId ? `/approvals?focus=${encodeURIComponent(approvalId)}` : "/approvals"}
          className="desk-focus shrink-0 rounded-full bg-dl-amber px-3 py-1.5 text-[12px] font-medium text-dl-ink">{L("sign")}</Link>
      ) : product.checkpoint ? (
        <Link href="/checkpoints" className="desk-focus shrink-0 rounded-full px-3 py-1.5 text-[12px] text-dl-leaf ring-1 ring-dl-leaf/40">{L("undo")}</Link>
      ) : null}
    </div>
  );
}
