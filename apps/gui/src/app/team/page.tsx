"use client";

import { useState } from "react";
import Link from "next/link";
import { useLang } from "@/components/desk/i18n";
import { Badge, Button, Code, ErrorNote, PageBody, PageHeader, Panel, useDeskData } from "@/components/desk/ui";
import { ComingSoon, TEAM_NOTICE_KEY, TeamEnabledNotice } from "@/components/desk/team";
import { desk, type TeamCapability } from "@/lib/desk-api";

export default function TeamPage() {
  const { t, lang } = useLang();
  const L = (en: string, thai: string) => (lang === "th" ? thai : en);
  const team = useDeskData(() => desk.team(), [], 60000);
  const runs = useDeskData(() => desk.subagents(10), [], 30000);
  const [notice, setNotice] = useState<{ open: boolean; preview: boolean }>({ open: false, preview: false });
  const [dismissed, setDismissed] = useState(false);

  // The notice is shown once, the first time the Desk sees the team switched on (the `team` starter is enabled when a team is created).
  // Read during render, not in an effect: the team status only arrives after the first render, so the server and the browser agree.
  const enabled = team.data?.enabled === true;
  const autoOpen = enabled && !dismissed && noticeUnseen();
  const open = notice.open || autoOpen;
  const preview = notice.open ? notice.preview : false;
  const closeNotice = () => {
    if (!preview) {
      try { window.localStorage.setItem(TEAM_NOTICE_KEY, "seen"); } catch { /* storage refused */ }
    }
    setDismissed(true);
    setNotice({ open: false, preview: false });
  };

  const caps = team.data?.capabilities ?? [];
  const works = caps.filter((c) => c.state === "works");
  const coming = caps.filter((c) => c.state !== "works");
  const text = (c: TeamCapability) => (lang === "th" ? c.th : c.en);
  const recent = runs.data?.runs ?? [];

  return (
    <>
      <PageHeader title={t("team")}
        lead={L("A team of agents that each work in their own space and propose; your rules (A) and your signature decide what becomes part of your work. Part of the Delentia AI agent runtime.",
          "ทีมเอเจนต์ที่แต่ละตัวทำงานในพื้นที่ของตัวเองและเป็นผู้เสนอ กฎของคุณ (A) และลายเซ็นของคุณเป็นผู้ตัดสินว่าอะไรจะกลายเป็นส่วนหนึ่งของงานคุณ เป็นส่วนหนึ่งของ Delentia AI agent runtime")}
        actions={team.data ? (enabled ? <Badge tone="leaf">{L("On", "เปิดแล้ว")}</Badge> : <ComingSoon lang={lang} detail={L("The team's inside is still being built", "ไส้ในของทีมยังอยู่ระหว่างพัฒนา")} />) : null} />
      <PageBody>
        {team.error ? <ErrorNote error={team.error} /> : null}
        {team.data && !enabled ? (
          <div role="note" className="mb-6 rounded-md border border-dl-amber/50 bg-dl-amber/10 px-4 py-3 text-[13px] leading-relaxed text-dl-amber">
            {L(`JITNA Team is not available yet: ${team.data.counts.works} parts work today, ${team.data.counts.coming_soon} are coming. Until then you can already split work across subagents (below), which run separately, are signed, share your budget, and cannot change your files.`,
              `JITNA Team ยังไม่พร้อมใช้: ใช้ได้วันนี้ ${team.data.counts.works} ส่วน กำลังมา ${team.data.counts.coming_soon} ส่วน ระหว่างนี้คุณแบ่งงานให้ subagent ได้แล้ว (ด้านล่าง) ซึ่งทำงานแยกกัน ลงลายเซ็น ใช้งบร่วมกับคุณ และแก้ไฟล์ของคุณไม่ได้`)}
          </div>
        ) : null}

        <div className="grid gap-6 xl:grid-cols-2">
          <Panel title={L("Works today", "ใช้ได้วันนี้")}>
            <ul className="space-y-3">
              {works.map((c) => (
                <li key={c.id} className="flex items-start gap-3">
                  <span aria-hidden="true" className="mt-[2px] text-dl-leaf">●</span>
                  <div className="min-w-0">
                    <p className="text-[13px] leading-relaxed text-dl-text">{text(c)}</p>
                    <p className="desk-mono mt-0.5 break-all text-[11px] text-dl-muted">{c.evidence}</p>
                  </div>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title={L("Coming soon", "กำลังมา")}>
            <ul className="space-y-3">
              {coming.map((c) => (
                <li key={c.id} className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 items-start gap-3">
                    <span aria-hidden="true" className="mt-[2px] text-dl-amber">◷</span>
                    <p className="text-[13px] leading-relaxed text-dl-muted">{text(c)}</p>
                  </div>
                  <span className="desk-mono shrink-0 text-[11px] text-dl-muted">{c.evidence}</span>
                </li>
              ))}
            </ul>
          </Panel>
        </div>

        {team.data ? (
          <Panel className="mt-6" title={L("The team rule", "กฎของทีม")}>
            <p className="desk-doc text-[14px] leading-relaxed text-dl-text">{lang === "th" ? team.data.rule_th : team.data.rule_en}</p>
            <p className="mt-3 text-[12px] leading-relaxed text-dl-muted">
              {L("When you create your first team, the team rules (the ", "เมื่อคุณสร้างทีมครั้งแรก กฎของทีม (starter ")}<Code>team</Code>
              {L(" starter) are switched on for you and a notice tells you what that means. You can switch them off on the ", ") จะถูกเปิดให้อัตโนมัติ และมีป้ายแจ้งว่าหมายความว่าอะไร คุณปิดได้ที่หน้า ")}
              <Link href="/fdia" className="desk-focus text-dl-leaf underline-offset-2 hover:underline">FDIA</Link>{L(" page.", "")}
            </p>
            <div className="mt-3">
              <Button tone="ghost" onClick={() => setNotice({ open: true, preview: !enabled })}>
                {enabled ? L("Show the notice again", "แสดงป้ายแจ้งอีกครั้ง") : L("Preview the notice", "ดูตัวอย่างป้ายแจ้ง")}
              </Button>
            </div>
          </Panel>
        ) : null}

        <Panel className="mt-6" title={L("Recent subagent runs", "การรัน subagent ล่าสุด")}
          aside={<Link href="/subagents" className="desk-focus desk-mono text-[12px] text-dl-leaf hover:underline">{L("Start subagents", "เริ่ม subagent")} →</Link>}>
          {runs.error ? <ErrorNote error={runs.error} /> : recent.length === 0 ? (
            <p className="text-[13px] text-dl-muted">{L("No subagent has run yet.", "ยังไม่มี subagent ที่เคยรัน")}</p>
          ) : (
            <ul className="space-y-2">
              {recent.slice(0, 5).map((r, i) => (
                <li key={`${r.goal}-${i}`} className="flex items-start justify-between gap-3 text-[13px]">
                  <span className="min-w-0 truncate text-dl-text">{r.goal}</span>
                  {r.success ? <Badge tone="leaf">{L("verified", "ตรวจผ่าน")}</Badge> : <Badge tone="rust">{L("not verified", "ไม่ผ่าน")}</Badge>}
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </PageBody>
      <TeamEnabledNotice lang={lang} open={open} preview={preview} onClose={closeNotice} />
    </>
  );
}

function noticeUnseen(): boolean {
  if (typeof window === "undefined") return false;
  try { return window.localStorage.getItem(TEAM_NOTICE_KEY) !== "seen"; } catch { return false; }
}
