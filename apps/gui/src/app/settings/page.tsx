"use client";

import { useEffect, useState } from "react";
import { Badge, Button, Code, PageBody, PageHeader, Panel } from "@/components/desk/ui";
import { useLang } from "@/components/desk/i18n";
import { ApprovalDevices } from "@/components/desk/ApprovalDevices";
import { UpdatePanel } from "@/components/desk/UpdatePanel";
import { GuardSettings } from "@/components/desk/GuardSwitch";
import Link from "next/link";
import { Search } from "lucide-react";
import { searchSettings } from "@/lib/settings-index";
import { forgetStoredApiKey, getGateway, getHealthStatus, getSessionApiKey, setSessionApiKey } from "@/lib/delentia-client";

const DEFAULT_GATEWAY = "http://localhost:8000";

export default function SettingsPage() {
  const { lang } = useLang();
  const L = (en: string, thai: string) => (lang === "th" ? thai : en);
  const [gateway, setGateway] = useState(DEFAULT_GATEWAY);
  const [token, setToken] = useState("");
  const [show, setShow] = useState(false);
  const [saved, setSaved] = useState(false);
  const [test, setTest] = useState<{ tone: "leaf" | "rust"; text: string } | null>(null);
  const [testing, setTesting] = useState(false);
  const [query, setQuery] = useState("");
  const found = query.trim() ? searchSettings(query) : [];

  useEffect(() => {
    forgetStoredApiKey();
    // Browser-only values, read after hydration so the static HTML and the first render agree.
    /* eslint-disable react-hooks/set-state-in-effect */
    setGateway(getGateway());
    setToken(getSessionApiKey() ?? "");
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);

  const save = () => {
    try {
      window.localStorage.setItem("delentia_gateway", gateway.trim() || DEFAULT_GATEWAY);
    } catch {
      /* storage blocked: the gateway then resets on reload */
    }
    setSessionApiKey(token);
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2500);
  };

  const check = async () => {
    setTesting(true);
    setTest(null);
    const health = await getHealthStatus(gateway.trim() || DEFAULT_GATEWAY);
    setTest(health.version === "offline"
      ? { tone: "rust", text: lang === "th" ? `เชื่อมต่อ ${gateway} ไม่ได้ เริ่ม API ด้วย delentia serve` : `${gateway} is not reachable. Start it with \`delentia serve\`.` }
      : { tone: "leaf", text: `${lang === "th" ? "เชื่อมต่อสำเร็จ" : "Reachable"}: ${health.service || "Delentia API"} v${health.version} (${health.status})` });
    setTesting(false);
  };

  return (
    <>
      <PageHeader title={lang === "th" ? "ตั้งค่า" : "Settings"}
        lead={lang === "th"
          ? "ที่อยู่ของ Delentia API และ token สำหรับเรียกใช้ token เก็บไว้ในหน่วยความจำของหน้าต่างนี้เท่านั้น ไม่ถูกเขียนลงดิสก์"
          : "Where the Delentia API lives and the token used to call it. The token is kept in this window's memory only, never written to disk."} />
      <PageBody>
        <div className="max-w-2xl space-y-6">
          {/* Round 120O (D5): find a setting by a word in Thai or English, wherever it lives in the Desk. */}
          <div role="search">
            <label className="relative block">
              <span className="sr-only">{L("Search settings", "ค้นหาการตั้งค่า")}</span>
              <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-dl-muted" />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} spellCheck={false}
                placeholder={L("Search settings, e.g. token, limit, Windows Hello", "ค้นหาการตั้งค่า เช่น โทเคน เพดาน Windows Hello")}
                className="desk-focus w-full rounded-full border border-dl-rule bg-dl-ink py-2.5 pl-9 pr-4 text-sm text-dl-text placeholder:text-dl-muted/70" />
            </label>
            {query.trim() ? (
              <div className="mt-3">
                <p role="status" className="text-[13px] text-dl-muted">{found.length ? L(`${found.length} found`, `พบ ${found.length} รายการ`) : L("Nothing matches. Try another word.", "ไม่พบ ลองคำอื่น")}</p>
                <ul className="mt-2 space-y-2">
                  {found.map((e) => (
                    <li key={e.id}>
                      <Link href={e.href} onClick={() => setQuery("")} className="desk-focus desk-surface block rounded-card border border-dl-rule bg-dl-panel px-4 py-3 hover:border-dl-fern">
                        <span className="block text-[14px] text-dl-text">{lang === "th" ? e.title.th : e.title.en}</span>
                        <span className="mt-0.5 block text-[13px] text-dl-muted">{lang === "th" ? e.what.th : e.what.en}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
          <div id="devices" className="scroll-mt-6"><ApprovalDevices /></div>
          <div id="updates" className="scroll-mt-6"><UpdatePanel /></div>
          <Panel title="API" id="api">
            <label className="block">
              <span className="text-[13px] text-dl-muted">{lang === "th" ? "ที่อยู่ Gateway" : "Gateway address"}</span>
              <input value={gateway} onChange={(e) => setGateway(e.target.value)} spellCheck={false}
                className="desk-focus desk-mono mt-1 w-full rounded border border-dl-rule bg-dl-ink px-3 py-2 text-sm text-dl-text" />
            </label>
            <label className="mt-4 block">
              <span className="text-[13px] text-dl-muted">{L("API token (", "โทเคน API (")}<Code>DELENTIA_API_TOKEN</Code>)</span>
              <div className="mt-1 flex gap-2">
                <input value={token} onChange={(e) => setToken(e.target.value)} type={show ? "text" : "password"} autoComplete="off" spellCheck={false}
                  placeholder={lang === "th" ? "ใช้เมื่อ API ต้องการ token" : "only needed when the API requires a token"}
                  className="desk-focus desk-mono w-full rounded border border-dl-rule bg-dl-ink px-3 py-2 text-sm text-dl-text placeholder:text-dl-muted/50" />
                <Button tone="ghost" onClick={() => setShow((v) => !v)}>{show ? (lang === "th" ? "ซ่อน" : "Hide") : (lang === "th" ? "แสดง" : "Show")}</Button>
              </div>
            </label>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <Button onClick={save}>{lang === "th" ? "บันทึก" : "Save"}</Button>
              <Button tone="ghost" onClick={check} disabled={testing}>{testing ? (lang === "th" ? "กำลังตรวจสอบ…" : "Checking…") : (lang === "th" ? "ทดสอบการเชื่อมต่อ" : "Test connection")}</Button>
              {saved ? <Badge tone="leaf">{lang === "th" ? "บันทึกแล้ว" : "saved"}</Badge> : null}
            </div>
            {test ? <p role="status" className={`mt-3 text-[13px] ${test.tone === "leaf" ? "text-dl-leaf" : "text-dl-rust"}`}>{test.text}</p> : null}
          </Panel>

          <Panel title={lang === "th" ? "การคุมเริ่มต้น" : "Default guard"} id="guard">
            <GuardSettings lang={lang as "th" | "en"} />
          </Panel>

          <Panel title={lang === "th" ? "อยู่ที่อื่น" : "Configured elsewhere"}>
            <ul className="space-y-2 text-sm leading-relaxed text-dl-muted">
              <li>{L("Model and provider: the ", "โมเดลและผู้ให้บริการ: หน้า ")}<Code>Models</Code>{L(" page, or ", " หรือคำสั่ง ")}<Code>delentia model set</Code>.</li>
              <li>{L("Who may approve actions: devices above, or an approver key (", "ใครอนุมัติการกระทำได้: อุปกรณ์ด้านบน หรือกุญแจผู้อนุมัติ (")}<Code>delentia approvals keygen</Code>, <Code>DELENTIA_APPROVER_PUBKEYS</Code>).</li>
              <li>{L("Chat channels and their allowlists: the ", "ช่องแชทและรายชื่อที่อนุญาต: หน้า ")}<Code>Channels</Code>{L(" page shows them; they are set by environment variables.", " แสดงให้ดู ตั้งค่าด้วยตัวแปรสภาพแวดล้อม")}</li>
              <li>{L("Pipeline and warm recall: ", "ไปป์ไลน์และการเรียกคืนแบบอุ่น: ")}<Code>DELENTIA_ALGORITHM_PIPELINE</Code>, <Code>DELENTIA_WARM_RECALL</Code> {L("(on under ", "(เปิดอยู่เมื่อใช้ ")}<Code>delentia serve</Code>).</li>
            </ul>
          </Panel>
        </div>
      </PageBody>
    </>
  );
}
