"use client";

import { useState } from "react";
import { useLang } from "@/components/desk/i18n";
import { ErrorNote, PageBody, PageHeader, fmtTime, useDeskData } from "@/components/desk/ui";
import { desk, type UsageView } from "@/lib/desk-api";

// Round 120O (D3, criteria in research/DESK_USAGE_D3_CRITERIA_R120.md): what the agent has used, from the episodes it recorded.
// The money is the meter's estimate at list prices, and the page says so next to the number. A cost the meter did not know is counted as unknown, never as $0.

type Text = { en: string; th: string };
const USAGE_TEXT = {
  title: { en: "Usage", th: "การใช้งาน" },
  lead: {
    en: "Tokens, model calls and the estimated cost of the agent's episodes, from what this computer recorded. Nothing here is sent anywhere.",
    th: "โทเคน จำนวนครั้งที่เรียกโมเดล และค่าใช้จ่ายโดยประมาณของงานที่เอเจนต์ทำ คำนวณจากสิ่งที่เครื่องนี้บันทึกไว้ ไม่มีข้อมูลใดถูกส่งออกไป",
  },
  window: { en: "Period", th: "ช่วงเวลา" },
  days: { en: "days", th: "วัน" },
  estimate: { en: "Estimated cost", th: "ค่าใช้จ่ายโดยประมาณ" },
  estimate_note: {
    en: "Estimated by the meter from list prices. The provider's bill can be different; check it on the provider's own page.",
    th: "ประมาณโดยมาตรวัดจากราคาที่ผู้ให้บริการประกาศ ยอดที่ผู้ให้บริการเรียกเก็บจริงอาจต่างจากนี้ ตรวจยอดจริงได้ที่หน้าของผู้ให้บริการ",
  },
  unknown: { en: "episodes with no known cost (not counted as $0)", th: "งานที่ไม่ทราบค่าใช้จ่าย (ไม่นับเป็น $0)" },
  last24: { en: "Last 24 hours", th: "24 ชั่วโมงล่าสุด" },
  of_limit: { en: "of the daily limit", th: "ของเพดานรายวัน" },
  no_limit: { en: "No daily limit is set.", th: "ยังไม่ได้ตั้งเพดานรายวัน" },
  limit_where: { en: "Set one on the Safety page.", th: "ตั้งได้ที่หน้า Safety" },
  totals: { en: "Totals", th: "ยอดรวม" },
  episodes: { en: "Episodes", th: "งานที่ทำ" },
  calls: { en: "Model calls", th: "ครั้งที่เรียกโมเดล" },
  input: { en: "Input tokens", th: "โทเคนขาเข้า" },
  output: { en: "Output tokens", th: "โทเคนขาออก" },
  cached: { en: "Cached input tokens", th: "โทเคนขาเข้าที่มาจากแคช" },
  cache_rate: { en: "Cache hit rate", th: "อัตราการใช้แคช" },
  not_recorded: { en: "not recorded", th: "ไม่ได้บันทึก" },
  by_model: { en: "By model", th: "แยกตามโมเดล" },
  model: { en: "Model", th: "โมเดล" },
  cost: { en: "Cost", th: "ค่าใช้จ่าย" },
  tokens: { en: "Tokens", th: "โทเคน" },
  by_day: { en: "By day (UTC)", th: "รายวัน (เวลา UTC)" },
  day: { en: "Day", th: "วัน" },
  show_table: { en: "Show as a table", th: "แสดงเป็นตาราง" },
  since: { en: "Collecting since", th: "เริ่มเก็บข้อมูลเมื่อ" },
  updated: { en: "Updated", th: "อัปเดต" },
  empty: { en: "No episodes in this period yet.", th: "ยังไม่มีงานในช่วงเวลานี้" },
  empty_lead: { en: "The numbers appear after the agent has done some work.", th: "ตัวเลขจะปรากฏหลังจากเอเจนต์ทำงาน" },
  unknown_short: { en: "unknown", th: "ไม่ทราบ" },
} satisfies Record<string, Text>;
type Key = keyof typeof USAGE_TEXT;

const WINDOWS = [7, 30, 90] as const;

function useT() {
  const { lang } = useLang();
  return (k: Key) => USAGE_TEXT[k][lang === "th" ? "th" : "en"];
}

function usd(n: number): string {
  if (n === 0) return "$0.00";
  return n < 0.01 ? `$${n.toFixed(4)}` : `$${n.toFixed(2)}`;
}

function int(n: number, lang: string): string {
  return n.toLocaleString(lang === "th" ? "th-TH" : "en-US");
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-dl-rule py-2 last:border-0">
      <dt className="text-[13px] text-dl-muted">{label}</dt>
      <dd className="desk-mono text-[14px] text-dl-text">{value}</dd>
    </div>
  );
}

function DayBars({ data }: { data: UsageView }) {
  const T = useT();
  const { lang } = useLang();
  const useCost = data.by_day.some((d) => d.cost_usd > 0);
  const values = data.by_day.map((d) => (useCost ? d.cost_usd : d.tokens));
  const max = Math.max(...values, 0);
  return (
    <figure className="mt-1">
      <div aria-hidden className="flex h-36 items-end gap-[3px]">
        {data.by_day.map((d, i) => {
          const h = max > 0 ? Math.max(2, Math.round((values[i] / max) * 100)) : 2;
          return (
            <div key={d.day} title={`${d.day}: ${useCost ? usd(d.cost_usd) : int(d.tokens, lang)}`} className="flex h-full min-w-0 flex-1 items-end">
              <div className={`w-full rounded-t-[4px] ${d.episodes ? "bg-dl-leaf/80" : "bg-dl-rule"}`} style={{ height: `${h}%` }} />
            </div>
          );
        })}
      </div>
      <figcaption className="desk-mono mt-2 flex justify-between text-[11px] text-dl-muted">
        <span>{data.by_day[0]?.day}</span>
        <span>{useCost ? T("cost") : T("tokens")}</span>
        <span>{data.by_day[data.by_day.length - 1]?.day}</span>
      </figcaption>
      <details className="mt-3 text-[13px]">
        <summary className="desk-focus cursor-pointer rounded-ctl text-dl-muted hover:text-dl-text">{T("show_table")}</summary>
        <div className="mt-2 max-h-64 overflow-auto" tabIndex={0} role="region" aria-label={T("by_day")}>
          <table className="desk-mono w-full text-[12px]">
            <thead><tr className="text-left text-dl-muted"><th className="py-1 pr-3 font-normal">{T("day")}</th><th className="py-1 pr-3 font-normal">{T("episodes")}</th><th className="py-1 pr-3 font-normal">{T("tokens")}</th><th className="py-1 font-normal">{T("cost")}</th></tr></thead>
            <tbody>
              {data.by_day.map((d) => (
                <tr key={d.day} className="border-t border-dl-rule">
                  <td className="py-1 pr-3">{d.day}</td><td className="py-1 pr-3">{d.episodes}</td><td className="py-1 pr-3">{int(d.tokens, lang)}</td>
                  <td className="py-1">{usd(d.cost_usd)}{d.episodes_unknown_cost ? ` + ${d.episodes_unknown_cost} ${T("unknown_short")}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

export default function UsagePage() {
  const T = useT();
  const { lang } = useLang();
  const [days, setDays] = useState<number>(30);
  const { data, error, reload } = useDeskData(() => desk.usage(days), [days], 30000);
  const t = data?.totals;

  return (
    <>
      <PageHeader title={T("title")} lead={T("lead")} actions={
        <div role="group" aria-label={T("window")} className="desk-mono flex rounded-full border border-dl-rule p-0.5 text-[12px]">
          {WINDOWS.map((w) => (
            <button key={w} type="button" onClick={() => setDays(w)} aria-pressed={days === w}
              className={`desk-focus min-h-[28px] rounded-full px-3 ${days === w ? "bg-dl-pine text-dl-text" : "text-dl-muted hover:text-dl-text"}`}>
              {w} {T("days")}
            </button>
          ))}
        </div>
      } />
      <PageBody>
        {error ? <ErrorNote error={error} onRetry={reload} /> : null}
        {data && t ? (
          <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <section aria-labelledby="usage-estimate" className="desk-surface rounded-card border border-dl-rule bg-dl-panel p-6">
              <h2 id="usage-estimate" className="text-[13px] text-dl-muted">{T("estimate")} · {data.days} {T("days")}</h2>
              <p className="desk-mono mt-2 text-[44px] font-semibold leading-none tracking-tight text-dl-text">{usd(t.cost_usd)}</p>
              <p className="mt-3 max-w-prose text-[13px] leading-relaxed text-dl-muted">{T("estimate_note")}</p>
              {t.episodes_unknown_cost ? (
                <p className="mt-2 text-[13px] text-dl-amber">{t.episodes_unknown_cost} {T("unknown")}</p>
              ) : null}
              {t.episodes ? <div className="mt-5"><DayBars data={data} /></div> : (
                <div className="mt-6 rounded-card border border-dashed border-dl-rule p-5">
                  <p className="text-[14px] text-dl-text">{T("empty")}</p>
                  <p className="mt-1 text-[13px] text-dl-muted">{T("empty_lead")}</p>
                </div>
              )}
            </section>

            <div className="grid content-start gap-5">
              <section aria-labelledby="usage-24h" className="desk-surface rounded-card border border-dl-rule bg-dl-panel p-5">
                <h2 id="usage-24h" className="text-[13px] text-dl-muted">{T("last24")}</h2>
                <p className="desk-mono mt-1 text-[22px] text-dl-text">
                  {usd(data.last_24h?.cost_usd ?? 0)}
                  {data.daily_limit_usd ? <span className="ml-2 text-[13px] text-dl-muted">/ {usd(data.daily_limit_usd)} {T("of_limit")}</span> : null}
                </p>
                {data.daily_limit_usd ? (
                  <div className="mt-3 h-2 overflow-hidden rounded-full bg-dl-rule" role="img"
                    aria-label={`${Math.round(Math.min(1, (data.last_24h?.cost_usd ?? 0) / data.daily_limit_usd) * 100)}% ${T("of_limit")}`}>
                    <div className="h-full rounded-full bg-dl-amber" style={{ width: `${Math.min(100, ((data.last_24h?.cost_usd ?? 0) / data.daily_limit_usd) * 100)}%` }} />
                  </div>
                ) : <p className="mt-2 text-[13px] text-dl-muted">{T("no_limit")} {T("limit_where")}</p>}
              </section>

              <section aria-labelledby="usage-totals" className="desk-surface rounded-card border border-dl-rule bg-dl-panel p-5">
                <h2 id="usage-totals" className="text-[13px] text-dl-muted">{T("totals")}</h2>
                <dl className="mt-2">
                  <Stat label={T("episodes")} value={int(t.episodes, lang)} />
                  <Stat label={T("calls")} value={int(t.llm_calls, lang)} />
                  <Stat label={T("input")} value={int(t.prompt_tokens, lang)} />
                  <Stat label={T("output")} value={int(t.completion_tokens, lang)} />
                  <Stat label={T("cached")} value={t.episodes_with_cache_data ? int(t.cached_prompt_tokens, lang) : T("not_recorded")} />
                  <Stat label={T("cache_rate")} value={t.cache_hit_rate === null ? T("not_recorded") : `${(t.cache_hit_rate * 100).toFixed(1)}%`} />
                </dl>
              </section>
            </div>

            {data.by_model.length ? (
              <section aria-labelledby="usage-models" className="desk-surface rounded-card border border-dl-rule bg-dl-panel p-5 lg:col-span-2">
                <h2 id="usage-models" className="text-[13px] text-dl-muted">{T("by_model")}</h2>
                <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label={T("by_model")}>
                  <table className="w-full min-w-[520px] text-[13px]">
                    <thead><tr className="text-left text-dl-muted">
                      <th className="py-2 pr-4 font-normal">{T("model")}</th><th className="py-2 pr-4 font-normal">{T("episodes")}</th>
                      <th className="py-2 pr-4 font-normal">{T("calls")}</th><th className="py-2 pr-4 font-normal">{T("tokens")}</th><th className="py-2 font-normal">{T("cost")}</th>
                    </tr></thead>
                    <tbody>
                      {data.by_model.map((m) => (
                        <tr key={m.model} className="border-t border-dl-rule">
                          <td className="desk-mono break-all py-2 pr-4 text-dl-text">{m.model}</td>
                          <td className="desk-mono py-2 pr-4">{int(m.episodes, lang)}</td>
                          <td className="desk-mono py-2 pr-4">{int(m.llm_calls, lang)}</td>
                          <td className="desk-mono py-2 pr-4">{int(m.prompt_tokens + m.completion_tokens, lang)}</td>
                          <td className="desk-mono py-2">{usd(m.cost_usd)}{m.episodes_unknown_cost ? <span className="text-dl-amber"> + {m.episodes_unknown_cost} {T("unknown_short")}</span> : null}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : null}

            <p className="desk-mono text-[12px] text-dl-muted lg:col-span-2">
              {T("since")}: {data.since ? fmtTime(data.since) : "-"} · {T("updated")}: {fmtTime(data.generated_at)}
            </p>
          </div>
        ) : null}
      </PageBody>
    </>
  );
}
