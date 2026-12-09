"use client";

import { useEffect, useRef, useState } from "react";
import { BookOpen, CircleHelp, ExternalLink, MessageSquareWarning, Sparkles } from "lucide-react";
import { useLang } from "./i18n";
import { useDeskData } from "./ui";
import { desk } from "@/lib/desk-api";
import { CHANGELOG_URL, GUIDES, REPORT_URL, guideUrl } from "@/lib/help-links";

// Round 120O (D5, research/DESK_HELP_SETTINGS_D5_CRITERIA_R120.md): help from the rail. A disclosure, not a modal: Escape closes it and
// focus goes back to the button. Every link opens the guide on GitHub in a new tab; nothing is sent from the Desk.

function HelpLinks({ onPick }: { onPick?: () => void }) {
  const { lang } = useLang();
  const th = lang === "th";
  const health = useDeskData(() => desk.health(), [], 60000);
  const item = "desk-focus flex items-center gap-2.5 rounded-ctl px-3 py-2 text-[13px] text-dl-text hover:bg-dl-pine/40";
  return (
    <div className="space-y-1">
      <p className="desk-mono px-3 pb-1 text-[12px] text-dl-muted">Delentia {health.data?.version ? `v${health.data.version}` : ""}</p>
      <a href={CHANGELOG_URL} target="_blank" rel="noreferrer noopener" onClick={onPick} className={item}>
        <Sparkles className="h-4 w-4 shrink-0 text-dl-leaf" aria-hidden /> <span className="flex-1">{th ? "มีอะไรใหม่" : "What's new"}</span>
        <ExternalLink className="h-3.5 w-3.5 text-dl-muted" aria-label={th ? "(เปิดแท็บใหม่)" : "(opens a new tab)"} />
      </a>
      <p className="desk-mono px-3 pt-2 text-[11px] uppercase tracking-[0.08em] text-dl-muted">{th ? "คู่มือ" : "Guides"}</p>
      <ul>
        {GUIDES.map((g) => (
          <li key={g.file}>
            <a href={guideUrl(g, th ? "th" : "en")} target="_blank" rel="noreferrer noopener" onClick={onPick} className={item}>
              <BookOpen className="h-4 w-4 shrink-0 text-dl-muted" aria-hidden /> <span className="flex-1">{th ? g.title.th : g.title.en}</span>
              <ExternalLink className="h-3.5 w-3.5 text-dl-muted" aria-label={th ? "(เปิดแท็บใหม่)" : "(opens a new tab)"} />
            </a>
          </li>
        ))}
      </ul>
      <a href={REPORT_URL} target="_blank" rel="noreferrer noopener" onClick={onPick} className={`${item} mt-1 border-t border-dl-rule pt-3`}>
        <MessageSquareWarning className="h-4 w-4 shrink-0 text-dl-amber" aria-hidden /> <span className="flex-1">{th ? "แจ้งปัญหา" : "Report a problem"}</span>
        <ExternalLink className="h-3.5 w-3.5 text-dl-muted" aria-label={th ? "(เปิดแท็บใหม่)" : "(opens a new tab)"} />
      </a>
    </div>
  );
}

/** The rail's Help button and its panel (wide screens). */
export function HelpButton() {
  const { lang } = useLang();
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!panel.current?.contains(t) && !button.current?.contains(t)) setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onDown);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("mousedown", onDown); };
  }, [open]);
  const label = lang === "th" ? "ช่วยเหลือ" : "Help";
  return (
    <div className="relative">
      <button ref={button} type="button" onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="desk-help"
        className={`desk-rail-link desk-focus w-full ${open ? "desk-rail-link-on" : ""}`}>
        <CircleHelp className="h-[18px] w-[18px]" aria-hidden />
        <span className="mt-1 block text-[10.5px] leading-tight">{label}</span>
      </button>
      {open ? (
        <div ref={panel} id="desk-help" role="region" aria-label={label}
          className="desk-surface fixed bottom-4 left-[92px] z-50 w-72 rounded-sheet border border-dl-rule bg-dl-panel p-2 shadow-2xl">
          <HelpLinks onPick={() => setOpen(false)} />
        </div>
      ) : null}
    </div>
  );
}

/** The same links inside the phone sheet, under a heading. */
export function HelpSection() {
  const { lang } = useLang();
  return (
    <section aria-labelledby="help-sheet" className="border-t border-dl-rule px-2 py-3">
      <h2 id="help-sheet" className="desk-mono px-3 pb-1 text-[11px] uppercase tracking-[0.1em] text-dl-muted">{lang === "th" ? "ช่วยเหลือ" : "Help"}</h2>
      <HelpLinks />
    </section>
  );
}
