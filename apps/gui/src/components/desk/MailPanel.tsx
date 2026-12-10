"use client";

import { useEffect, useState } from "react";
import { Mail } from "lucide-react";
import { useLang } from "@/components/desk/i18n";
import { desk, type MailSettings, type MailView } from "@/lib/desk-api";

// Round 120P DS6 (criteria research/DESK_MAIL_DS6_CRITERIA_R120.md): where the agent's signed messages go out, and what went out.
// The password is typed here and kept sealed on this computer; no route ever sends it back, so the page only says whether one is saved.

type Text = { en: string; th: string };
const M = {
  title: { en: "Mail: sending after your signature", th: "อีเมล: ส่งหลังคุณลงชื่อ" },
  lead: {
    en: "The agent only drafts. A message is sent once, after you sign that exact draft, and only to the recipients listed here.",
    th: "เอเจนต์แค่ร่าง จดหมายจะถูกส่งครั้งเดียวหลังคุณลงชื่อร่างนั้น และส่งได้เฉพาะผู้รับที่อยู่ในรายชื่อนี้",
  },
  ready: { en: "Ready to send after a signature", th: "พร้อมส่งหลังลงชื่อ" },
  not_ready: { en: "Not ready. Not set yet:", th: "ยังไม่พร้อม ยังไม่ได้ตั้ง:" },
  env_note: { en: "Set outside the Desk (the environment wins):", th: "ตั้งไว้นอก Desk (ค่าจากระบบมีผลก่อน):" },
  address: { en: "Sender address", th: "อีเมลผู้ส่ง" },
  host: { en: "Mail server (SMTP)", th: "เซิร์ฟเวอร์อีเมล (SMTP)" },
  port: { en: "Port", th: "พอร์ต" },
  starttls: { en: "Use STARTTLS (port 587); otherwise TLS from the start (port 465)", th: "ใช้ STARTTLS (พอร์ต 587) ถ้าไม่เลือกจะใช้ TLS ตั้งแต่ต้น (พอร์ต 465)" },
  allowed: { en: "Allowed recipients (addresses or @domain, one per line)", th: "ผู้รับที่อนุญาต (อีเมลหรือ @โดเมน บรรทัดละหนึ่ง)" },
  save: { en: "Save settings", th: "บันทึกการตั้งค่า" },
  saved: { en: "Saved.", th: "บันทึกแล้ว" },
  password: { en: "Password or app password", th: "รหัสผ่านหรือรหัสผ่านสำหรับแอป" },
  pw_saved: { en: "A password is saved on this computer (it is never shown).", th: "มีรหัสผ่านเก็บไว้ในเครื่องนี้แล้ว (ไม่แสดงให้เห็น)" },
  pw_none: { en: "No password is saved.", th: "ยังไม่ได้เก็บรหัสผ่าน" },
  pw_save: { en: "Save password", th: "เก็บรหัสผ่าน" },
  pw_forget: { en: "Forget password", th: "ลืมรหัสผ่าน" },
  ledger: { en: "What was sent", th: "สิ่งที่ส่งไปแล้ว" },
  ledger_none: { en: "Nothing has been sent yet.", th: "ยังไม่มีการส่ง" },
  when: { en: "When", th: "เมื่อ" },
  to: { en: "To", th: "ถึง" },
  status: { en: "Result", th: "ผล" },
  approval: { en: "Signed approval", th: "รายการที่ลงชื่อ" },
  sent: { en: "sent", th: "ส่งแล้ว" },
  sending: { en: "result unknown: check the mailbox", th: "ไม่ทราบผล: ตรวจกล่องจดหมาย" },
  failed: { en: "not sent", th: "ไม่ได้ส่ง" },
} satisfies Record<string, Text>;
type Key = keyof typeof M;

const EMPTY: MailSettings = { address: "", smtp_host: "", smtp_port: 587, starttls: true, allowed: [] };

function when(epoch: number | null, th: boolean): string {
  if (!epoch) return "-";
  return new Date(epoch * 1000).toLocaleString(th ? "th-TH-u-ca-gregory" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
}

// The server says which settings are missing in a fixed English sentence; the page shows only the setting names, in either language.
function missingNames(text: string): string {
  return text.replace(/^mail is not set up:\s*/, "").replace(/\s*not set$/, "");
}

const FIELD = "desk-focus mt-1 w-full rounded-ctl border border-dl-rule bg-dl-bg px-3 py-2 text-[14px] text-dl-text";

export default function MailPanel() {
  const { lang } = useLang();
  const th = lang === "th";
  const T = (k: Key) => M[k][th ? "th" : "en"];
  const [view, setView] = useState<MailView | null>(null);
  const [form, setForm] = useState<MailSettings>(EMPTY);
  const [allowedText, setAllowedText] = useState("");
  const [password, setPassword] = useState("");
  const [note, setNote] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const take = (v: MailView) => {
    setView(v);
    if (v.settings) {
      setForm(v.settings);
      setAllowedText(v.settings.allowed.join("\n"));
    }
  };
  useEffect(() => {
    desk.mail().then(take).catch((e: unknown) => setNote({ kind: "error", text: String(e instanceof Error ? e.message : e) }));
  }, []);

  async function run(action: () => Promise<MailView>, ok: string) {
    setBusy(true);
    setNote(null);
    try {
      const v = await action();
      const ledger = view?.ledger;
      take({ ...v, ledger: v.ledger ?? ledger });
      setNote({ kind: "ok", text: ok });
    } catch (e) {
      setNote({ kind: "error", text: String(e instanceof Error ? e.message : e) });
    } finally {
      setBusy(false);
    }
  }

  const allowed = allowedText.split(/[\s,]+/).filter(Boolean);
  const statusText = (s: string) => (s === "sent" ? T("sent") : s === "sending" ? T("sending") : T("failed"));

  return (
    <section aria-labelledby="connect-mail" className="desk-surface min-w-0 rounded-card border border-dl-rule bg-dl-panel p-5">
      <h2 id="connect-mail" className="flex items-center gap-2 text-[13px] text-dl-muted"><Mail className="h-4 w-4" aria-hidden />{T("title")}</h2>
      <p className="mt-2 text-[13px] leading-relaxed text-dl-text">{T("lead")}</p>
      {view ? (
        <p className={`mt-3 text-[13px] ${view.ready ? "text-dl-leaf" : "text-dl-amber"}`}>
          {view.ready ? T("ready") : <>{T("not_ready")} <span className="desk-mono break-words">{missingNames(view.missing)}</span></>}
        </p>
      ) : null}
      {view?.from_environment.length ? (
        <p className="mt-1 text-[12px] text-dl-muted">{T("env_note")} <span className="desk-mono break-all">{view.from_environment.join(", ")}</span></p>
      ) : null}

      <form
        className="mt-4 grid gap-3"
        onSubmit={(e) => { e.preventDefault(); void run(() => desk.mailSave({ ...form, allowed }), T("saved")); }}
      >
        <label className="text-[13px] text-dl-text">{T("address")}
          <input className={FIELD} type="email" autoComplete="off" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        </label>
        <div className="grid grid-cols-[minmax(0,1fr)_6rem] gap-3">
          <label className="min-w-0 text-[13px] text-dl-text">{T("host")}
            <input className={FIELD} autoComplete="off" spellCheck={false} value={form.smtp_host} onChange={(e) => setForm({ ...form, smtp_host: e.target.value })} />
          </label>
          <label className="text-[13px] text-dl-text">{T("port")}
            <input className={FIELD} inputMode="numeric" value={String(form.smtp_port)} onChange={(e) => setForm({ ...form, smtp_port: Number(e.target.value.replace(/\D/g, "")) || 0 })} />
          </label>
        </div>
        <label className="flex items-start gap-2 text-[13px] text-dl-text">
          <input type="checkbox" className="desk-focus mt-1" checked={form.starttls} onChange={(e) => setForm({ ...form, starttls: e.target.checked })} />
          <span>{T("starttls")}</span>
        </label>
        <label className="text-[13px] text-dl-text">{T("allowed")}
          <textarea className={`${FIELD} desk-mono min-h-20`} spellCheck={false} value={allowedText} onChange={(e) => setAllowedText(e.target.value)} />
        </label>
        <div><button type="submit" disabled={busy} className="desk-focus min-h-10 rounded-ctl border border-dl-leaf bg-dl-pine/30 px-4 text-[14px] font-medium text-dl-leaf hover:bg-dl-pine disabled:opacity-60">{T("save")}</button></div>
      </form>

      <form
        className="mt-5 grid gap-2 border-t border-dl-rule pt-4"
        onSubmit={(e) => { e.preventDefault(); const pw = password; setPassword(""); void run(() => desk.mailPassword(pw), T("pw_saved")); }}
      >
        <p className="text-[13px] text-dl-muted">{view?.password_saved ? T("pw_saved") : T("pw_none")}</p>
        <label className="text-[13px] text-dl-text">{T("password")}
          <input className={FIELD} type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <div className="flex flex-wrap gap-2">
          <button type="submit" disabled={busy || !password} className="desk-focus min-h-10 rounded-ctl border border-dl-leaf/60 px-4 text-[14px] text-dl-leaf disabled:opacity-60">{T("pw_save")}</button>
          {view?.password_saved ? (
            <button type="button" disabled={busy} onClick={() => void run(() => desk.mailPasswordForget(), T("pw_none"))}
              className="desk-focus min-h-10 rounded-ctl border border-dl-rule px-4 text-[14px] text-dl-text disabled:opacity-60">{T("pw_forget")}</button>
          ) : null}
        </div>
      </form>

      {note ? <p role={note.kind === "error" ? "alert" : "status"} className={`mt-3 text-[13px] ${note.kind === "error" ? "text-dl-rust" : "text-dl-leaf"}`}>{note.text}</p> : null}

      <h3 className="mt-6 text-[13px] text-dl-muted">{T("ledger")}</h3>
      {view?.ledger?.length ? (
        <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label={T("ledger")}>
          <table className="w-full text-left text-[13px]">
            <thead className="text-dl-muted"><tr><th className="py-1 pr-3 font-normal">{T("when")}</th><th className="py-1 pr-3 font-normal">{T("to")}</th><th className="py-1 pr-3 font-normal">{T("status")}</th><th className="py-1 font-normal">{T("approval")}</th></tr></thead>
            <tbody>
              {view.ledger.map((r) => (
                <tr key={`${r.approval_id}-${r.created_at}`} className="border-t border-dl-rule align-top">
                  <td className="py-1.5 pr-3 whitespace-nowrap text-dl-muted">{when(r.sent_at ?? r.created_at, th)}</td>
                  <td className="desk-mono py-1.5 pr-3 break-all text-dl-text">{r.to.join(", ")}</td>
                  <td className={`py-1.5 pr-3 ${r.status === "sent" ? "text-dl-leaf" : "text-dl-amber"}`}>{statusText(r.status)}{r.error ? <span className="block text-[12px] text-dl-muted">{r.error}</span> : null}</td>
                  <td className="desk-mono py-1.5 text-dl-muted">{r.approval_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="mt-2 text-[13px] text-dl-muted">{T("ledger_none")}</p>}
    </section>
  );
}
