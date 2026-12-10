"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

export type Lang = "th" | "en";

// Navigation and shared wording. Page bodies keep the runtime's own terms
// (FDIA, RCT-7, JITNA) untranslated, the way the Architect writes them.
const DICT = {
  status: { en: "Status", th: "สถานะ" },
  inbox: { en: "Waiting for you", th: "รอคุณ" },
  usage: { en: "Usage", th: "การใช้งาน" },
  connect: { en: "Connect", th: "เชื่อมต่อ" },
  rail_inbox: { en: "Waiting", th: "รอคุณ" },
  more: { en: "More", th: "เพิ่มเติม" },
  context_open: { en: "Show all pages", th: "แสดงทุกหน้า" },
  context_close: { en: "Hide all pages", th: "ซ่อนรายการหน้า" },
  this_group: { en: "You are here", th: "อยู่ที่นี่" },
  chat: { en: "Chat", th: "แชท" },
  sessions: { en: "Sessions", th: "เซสชัน" },
  subagents: { en: "Subagents", th: "Subagent" },
  team: { en: "JITNA Team", th: "JITNA Team" },
  memory: { en: "Memory", th: "ความจำ" },
  growth: { en: "Growth", th: "การเติบโต" },
  algorithms: { en: "Algorithms", th: "อัลกอริทึม" },
  sovereignty: { en: "Sovereignty", th: "อธิปไตยข้อมูล" },
  jitna: { en: "JITNA", th: "JITNA" },
  fdia: { en: "FDIA", th: "FDIA" },
  forge: { en: "Forge", th: "Forge" },
  hooks: { en: "Hooks", th: "Hooks" },
  law: { en: "Law Pack", th: "ตัวบทกฎหมาย" },
  learning: { en: "Learning", th: "การเรียนรู้" },
  governance: { en: "Governance", th: "ธรรมาภิบาล" },
  signatures: { en: "Signatures", th: "ลายเซ็น" },
  identity: { en: "People", th: "ผู้ใช้" },
  safety: { en: "Safety", th: "ความปลอดภัย" },
  approvals: { en: "Approvals", th: "อนุมัติ" },
  questions: { en: "Questions", th: "คำถาม" },
  checkpoints: { en: "Checkpoints", th: "Checkpoint" },
  library: { en: "Library", th: "คลังไฟล์" },
  audit: { en: "Audit", th: "Audit" },
  models: { en: "Models", th: "โมเดล" },
  skills: { en: "Skills", th: "สกิล" },
  tools: { en: "Tools", th: "เครื่องมือ" },
  cron: { en: "Cron", th: "งานตามเวลา" },
  channels: { en: "Channels", th: "ช่องทาง" },
  experiments: { en: "Experiments", th: "การทดลอง" },
  labs: { en: "Labs", th: "Labs" },
  settings: { en: "Settings", th: "ตั้งค่า" },
  group_work: { en: "Work", th: "งาน" },
  group_gates: { en: "Gates and proof", th: "ประตูและหลักฐาน" },
  group_memory: { en: "Memory and learning", th: "ความจำและการเรียนรู้" },
  group_connect: { en: "Connections", th: "การเชื่อมต่อ" },
  group_system: { en: "People", th: "ผู้ใช้" },
  mode_simple: { en: "Simple", th: "ง่าย" },
  mode_advanced: { en: "Advanced", th: "ขั้นสูง" },
  system: { en: "System", th: "ระบบ" },
  api_up: { en: "API up", th: "API ทำงาน" },
  api_down: { en: "API unreachable", th: "ต่อ API ไม่ได้" },
  daemon: { en: "Daemon", th: "Daemon" },
  running: { en: "running", th: "ทำงาน" },
  stopped: { en: "stopped", th: "หยุด" },
  pending: { en: "pending", th: "รออนุมัติ" },
  chain: { en: "Audit chain", th: "โซ่บันทึกตรวจสอบ" },
  verified: { en: "verified", th: "ตรวจผ่าน" },
  broken: { en: "BROKEN", th: "เสียหาย" },
  not_checked: { en: "not checked yet", th: "ยังไม่ได้ตรวจ" },
  new_chat: { en: "New chat", th: "แชทใหม่" },
  loading: { en: "Loading", th: "กำลังโหลด" },
  retry: { en: "Retry", th: "ลองใหม่" },
} as const;

export type DictKey = keyof typeof DICT;

type Ctx = { lang: Lang; setLang: (l: Lang) => void; t: (k: DictKey) => string };
const LangContext = createContext<Ctx>({ lang: "th", setLang: () => {}, t: (k) => DICT[k].th });

const STORAGE_KEY = "delentia-desk-lang";

export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("th");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      // Read after hydration on purpose: reading storage during render would differ from the static HTML.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (saved === "en" || saved === "th") setLangState(saved);
    } catch {
      /* storage blocked: keep Thai */
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    try {
      window.localStorage.setItem(STORAGE_KEY, l);
    } catch {
      /* storage blocked */
    }
  }, []);

  const t = useCallback((k: DictKey) => DICT[k][lang], [lang]);
  return <LangContext.Provider value={{ lang, setLang, t }}>{children}</LangContext.Provider>;
}

export const useLang = () => useContext(LangContext);
