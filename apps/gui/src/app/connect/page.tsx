"use client";

import Link from "next/link";
import { Globe, Lock, PlugZap, ServerCog, Terminal } from "lucide-react";
import { useLang } from "@/components/desk/i18n";
import { Code, ErrorNote, PageBody, PageHeader, useDeskData } from "@/components/desk/ui";
import { desk, type ConnectServer } from "@/lib/desk-api";
import MailPanel from "@/components/desk/MailPanel";

// Round 120O (D6, criteria research/DESK_CONNECT_D6_CRITERIA_R120.md): what the agent can reach outside itself, and how much each thing is trusted,
// exactly as the owner configured it. The tool servers are read only (a server is turned off in the owner's file); since Round 120P DS6 the Mail panel saves the
// mail settings and a sealed password (owner routes, nothing is ever sent back).

type Text = { en: string; th: string };
const C = {
  title: { en: "Connect", th: "เชื่อมต่อ" },
  lead: {
    en: "Outside tools the agent can use, and how much each is trusted. Every call still passes your rules; a tool you have not marked read-only waits for your signature every time.",
    th: "เครื่องมือภายนอกที่เอเจนต์ใช้ได้ และความไว้ใจของแต่ละตัว ทุกครั้งที่เรียกยังผ่านกฎของคุณ เครื่องมือที่คุณไม่ได้ระบุว่าอ่านอย่างเดียว ต้องรอคุณลงชื่อทุกครั้ง",
  },
  servers: { en: "Tool servers", th: "เซิร์ฟเวอร์เครื่องมือ" },
  none: { en: "No outside tool server is set up.", th: "ยังไม่ได้ตั้งเซิร์ฟเวอร์เครื่องมือภายนอก" },
  none_lead: { en: "The agent uses only its own tools. Add a server in the file below.", th: "เอเจนต์ใช้เฉพาะเครื่องมือของตัวเอง เพิ่มเซิร์ฟเวอร์ได้ในไฟล์ด้านล่าง" },
  broken: { en: "The settings file cannot be used, so no outside tool is available:", th: "ไฟล์ตั้งค่าใช้ไม่ได้ จึงยังไม่มีเครื่องมือภายนอกให้ใช้:" },
  local: { en: "Program on this computer", th: "โปรแกรมบนเครื่องนี้" },
  remote: { en: "Remote server", th: "เซิร์ฟเวอร์ระยะไกล" },
  http_service: { en: "Your HTTP service", th: "บริการ HTTP ของคุณ" },
  on: { en: "On", th: "เปิด" },
  off: { en: "Off", th: "ปิด" },
  pinned: { en: "Tool list pinned", th: "ล็อกรายการเครื่องมือแล้ว" },
  not_pinned: { en: "Tool list not pinned", th: "ยังไม่ได้ล็อกรายการเครื่องมือ" },
  oauth: { en: "OAuth", th: "OAuth" },
  persistent: { en: "Keeps a session", th: "เปิดค้างไว้" },
  region: { en: "Region", th: "ภูมิภาค" },
  readonly: { en: "Read-only: runs after the gate judges it", th: "อ่านอย่างเดียว: ทำงานหลังผ่านการตัดสินของประตู" },
  exempt: { en: "Still runs after outside text was read", th: "ยังทำงานได้หลังอ่านข้อความจากภายนอก" },
  rest: { en: "Every other tool of this server waits for your signature on every call.", th: "เครื่องมืออื่นทั้งหมดของเซิร์ฟเวอร์นี้ต้องรอคุณลงชื่อทุกครั้ง" },
  env: { en: "Receives these variables (names only)", th: "ได้รับตัวแปรเหล่านี้ (แสดงเฉพาะชื่อ)" },
  nothing: { en: "none", th: "ไม่มี" },
  add: { en: "Add or change a server", th: "เพิ่มหรือแก้เซิร์ฟเวอร์" },
  file: { en: "Settings file", th: "ไฟล์ตั้งค่า" },
  missing: { en: "(does not exist yet)", th: "(ยังไม่มีไฟล์)" },
  add_steps: {
    en: "Edit the file, then check what a server offers. To turn one off, set \"enabled\": false; nothing is deleted.",
    th: "แก้ไฟล์ แล้วตรวจว่าเซิร์ฟเวอร์มีเครื่องมืออะไร ถ้าจะปิดเซิร์ฟเวอร์ ให้ตั้ง \"enabled\": false โดยไม่ต้องลบ",
  },
  bridge: { en: "Turn your own HTTP service (with OpenAPI) into tools:", th: "เปลี่ยนบริการ HTTP ของคุณ (ที่มี OpenAPI) ให้เป็นเครื่องมือ:" },
  more: { en: "Also available to the agent", th: "สิ่งที่เอเจนต์ใช้ได้เพิ่ม" },
  starter: { en: "Starter skills", th: "ทักษะเริ่มต้น" },
  installed: { en: "installed", th: "ติดตั้งแล้ว" },
  of: { en: "of", th: "จาก" },
  forged: { en: "Tools the system wrote, signed by a person", th: "เครื่องมือที่ระบบเขียนเอง และมีคนลงชื่อแล้ว" },
  active: { en: "active", th: "ใช้งาน" },
  turned_off: { en: "turned off", th: "ปิดอยู่" },
  open_forge: { en: "Open Forge", th: "เปิดหน้า Forge" },
  open_tools: { en: "See every tool", th: "ดูเครื่องมือทั้งหมด" },
} satisfies Record<string, Text>;
type Key = keyof typeof C;

const KIND_ICON = { local: Terminal, remote: Globe, http_service: ServerCog } as const;

function useT() {
  const { lang } = useLang();
  return (k: Key) => C[k][lang === "th" ? "th" : "en"];
}

function ToolList({ label, names, tone }: { label: string; names: string[]; tone: string }) {
  const T = useT();
  return (
    <div className="mt-3">
      <p className="text-[12px] text-dl-muted">{label}</p>
      <p className="mt-1 flex flex-wrap gap-1.5">
        {names.length ? names.map((n) => <span key={n} className={`desk-mono rounded-chip px-2 py-0.5 text-[12px] ring-1 ${tone}`}>{n}</span>)
          : <span className="text-[12px] text-dl-muted">{T("nothing")}</span>}
      </p>
    </div>
  );
}

function ServerCard({ s }: { s: ConnectServer }) {
  const T = useT();
  const Icon = KIND_ICON[s.kind] ?? PlugZap;
  return (
    <li className={`desk-surface min-w-0 rounded-card border border-dl-rule bg-dl-panel p-5 ${s.enabled ? "" : "opacity-80"}`}>
      <div className="flex min-w-0 items-start gap-3">
        <span aria-hidden className="grid h-10 w-10 shrink-0 place-items-center rounded-ctl bg-dl-pine/40 text-dl-leaf ring-1 ring-dl-leaf/20"><Icon className="h-5 w-5" /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="desk-mono text-[15px] text-dl-text">{s.name}</h3>
            <span className={`rounded-full px-2 py-px text-[12px] ring-1 ${s.enabled ? "text-dl-leaf ring-dl-leaf/40" : "text-dl-muted ring-dl-rule"}`}>{s.enabled ? T("on") : T("off")}</span>
          </div>
          <p className="mt-0.5 text-[13px] text-dl-muted">{T(s.kind)} · <span className="desk-mono break-all">{s.where}</span></p>
          <p className="mt-2 flex flex-wrap gap-1.5 text-[12px]">
            <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 ring-1 ${s.pinned ? "text-dl-leaf ring-dl-leaf/40" : "text-dl-amber ring-dl-amber/40"}`}>
              <Lock className="h-3 w-3" aria-hidden />{s.pinned ? T("pinned") : T("not_pinned")}
            </span>
            {s.oauth ? <span className="rounded-full px-2 py-0.5 text-dl-muted ring-1 ring-dl-rule">{T("oauth")}</span> : null}
            {s.persistent ? <span className="rounded-full px-2 py-0.5 text-dl-muted ring-1 ring-dl-rule">{T("persistent")}</span> : null}
            {s.region ? <span className="rounded-full px-2 py-0.5 text-dl-muted ring-1 ring-dl-rule">{T("region")} {s.region}</span> : null}
          </p>
        </div>
      </div>
      <ToolList label={T("readonly")} names={s.read_only_tools} tone="text-dl-leaf ring-dl-leaf/30" />
      <ToolList label={T("exempt")} names={s.taint_exempt_tools} tone="text-dl-amber ring-dl-amber/30" />
      <p className="mt-3 text-[13px] text-dl-text">{T("rest")}</p>
      <ToolList label={T("env")} names={s.env_names} tone="text-dl-muted ring-dl-rule" />
    </li>
  );
}

export default function ConnectPage() {
  const T = useT();
  const { data, error, reload } = useDeskData(() => desk.connect(), [], 30000);
  return (
    <>
      <PageHeader title={T("title")} lead={T("lead")} />
      <PageBody>
        {error ? <ErrorNote error={error} onRetry={reload} /> : null}
        {data ? (
          <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <section aria-labelledby="connect-servers" className="min-w-0">
              <h2 id="connect-servers" className="mb-3 text-[13px] text-dl-muted">{T("servers")} ({data.servers.length})</h2>
              {data.config_error ? (
                <div role="alert" className="mb-4 rounded-card border border-dl-rust/50 bg-dl-rust/10 p-4 text-[13px] text-dl-text">
                  {T("broken")} <span className="desk-mono break-words">{data.config_error}</span>
                </div>
              ) : null}
              {data.servers.length ? (
                <ul className="space-y-4">{data.servers.map((s) => <ServerCard key={s.name} s={s} />)}</ul>
              ) : !data.config_error ? (
                <div className="rounded-card border border-dashed border-dl-rule p-6">
                  <p className="text-[14px] text-dl-text">{T("none")}</p>
                  <p className="mt-1 text-[13px] text-dl-muted">{T("none_lead")}</p>
                </div>
              ) : null}
            </section>

            <div className="grid min-w-0 content-start gap-5">
              <MailPanel />
              <section aria-labelledby="connect-add" className="desk-surface min-w-0 rounded-card border border-dl-rule bg-dl-panel p-5">
                <h2 id="connect-add" className="text-[13px] text-dl-muted">{T("add")}</h2>
                <p className="mt-2 text-[13px] text-dl-muted">{T("file")}</p>
                <p className="desk-mono mt-1 break-all text-[13px] text-dl-text">{data.config_path} {data.config_exists ? null : <span className="text-dl-muted">{T("missing")}</span>}</p>
                <p className="mt-3 text-[13px] leading-relaxed text-dl-text">{T("add_steps")}</p>
                <p className="mt-2 flex flex-wrap gap-2"><Code>delentia mcp list</Code><Code>delentia mcp inspect &lt;name&gt;</Code></p>
                <p className="mt-4 text-[13px] text-dl-text">{T("bridge")}</p>
                <p className="mt-1 break-all"><Code>python -m rct_control_plane.openapi_mcp_bridge --name orders --base-url http://127.0.0.1:9000 --print-config</Code></p>
              </section>

              <section aria-labelledby="connect-more" className="desk-surface min-w-0 rounded-card border border-dl-rule bg-dl-panel p-5">
                <h2 id="connect-more" className="text-[13px] text-dl-muted">{T("more")}</h2>
                <dl className="mt-2 space-y-3 text-[13px]">
                  <div>
                    <dt className="text-dl-text">{T("starter")}</dt>
                    <dd className="desk-mono text-dl-muted">{data.starter_skills.installed ?? "-"} {T("installed")} {T("of")} {data.starter_skills.available} · <Code>delentia skills starter install</Code></dd>
                  </div>
                  <div>
                    <dt className="text-dl-text">{T("forged")}</dt>
                    <dd className="desk-mono text-dl-muted">{data.forged_tools.active} {T("active")} · {data.forged_tools.off} {T("turned_off")} · <Link href="/forge" className="desk-focus text-dl-leaf underline underline-offset-2">{T("open_forge")}</Link></dd>
                  </div>
                </dl>
                <p className="mt-4"><Link href="/tools" className="desk-focus text-[13px] text-dl-leaf underline underline-offset-2">{T("open_tools")}</Link></p>
              </section>
            </div>
          </div>
        ) : null}
      </PageBody>
    </>
  );
}
