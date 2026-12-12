/**
 * Round 120O (D5, research/DESK_HELP_SETTINGS_D5_CRITERIA_R120.md): every setting a person may look for, and where it is changed.
 * Pure data and a search function (no React), so a node test can check that every link goes to a real page or a real anchor.
 * A search matches both languages, so a Thai word finds an entry while the Desk is in English, and the reverse.
 */
export type SettingEntry = {
  id: string;
  href: string;
  title: { en: string; th: string };
  what: { en: string; th: string };
  words: string;              // extra words to match, both languages, space separated
};

export const SETTINGS: SettingEntry[] = [
  { id: "devices", href: "/settings#devices", title: { en: "Approval devices", th: "อุปกรณ์สำหรับอนุมัติ" },
    what: { en: "Add a device (Windows Hello, a security key) that can sign approvals.", th: "เพิ่มอุปกรณ์ (Windows Hello, กุญแจความปลอดภัย) ที่ใช้ลงชื่ออนุมัติได้" },
    words: "passkey webauthn hello fingerprint sign approve signature พาสคีย์ ลายนิ้วมือ ลงชื่อ อนุมัติ ลายเซ็น" },
  { id: "updates", href: "/settings#updates", title: { en: "Version and updates", th: "เวอร์ชันและการอัปเดต" },
    what: { en: "See the running version and whether a newer one is out.", th: "ดูเวอร์ชันที่ใช้อยู่ และมีรุ่นใหม่หรือไม่" },
    words: "version update upgrade pypi release เวอร์ชัน อัปเดต รุ่นใหม่" },
  { id: "api", href: "/settings#api", title: { en: "API address and token", th: "ที่อยู่ API และโทเคน" },
    what: { en: "Where the Desk finds the agent, and the token it uses.", th: "Desk หาเอเจนต์ได้ที่ไหน และใช้โทเคนอะไร" },
    words: "api gateway address url token key port connection ที่อยู่ โทเคน คีย์ เชื่อมต่อ พอร์ต" },
  { id: "guard", href: "/settings#guard", title: { en: "Default autonomy mode", th: "โหมดการคุมเริ่มต้น" },
    what: { en: "Flow or strict: how much the agent may do before it asks.", th: "ลื่นไหลหรือเข้มงวด: เอเจนต์ทำได้แค่ไหนก่อนถาม" },
    words: "guard autonomy mode flow strict การคุม โหมด ลื่นไหล เข้มงวด" },
  { id: "models", href: "/llm", title: { en: "Model and provider", th: "โมเดลและผู้ให้บริการ" },
    what: { en: "Choose the language model, its provider and its key.", th: "เลือกโมเดลภาษา ผู้ให้บริการ และคีย์" },
    words: "model provider openrouter ollama llm key local โมเดล ผู้ให้บริการ คีย์" },
  { id: "connect", href: "/connect", title: { en: "Outside tools and services", th: "เครื่องมือและบริการภายนอก" },
    what: { en: "MCP servers and your HTTP services the agent can use, and how much each is trusted.", th: "เซิร์ฟเวอร์ MCP และบริการ HTTP ของคุณที่เอเจนต์ใช้ได้ และระดับความไว้ใจของแต่ละตัว" },
    words: "mcp server tool connect openapi bridge integration trust plugin เชื่อมต่อ เครื่องมือ บริการ ภายนอก ความไว้ใจ" },
  { id: "mail", href: "/connect", title: { en: "Mail for sending after a signature", th: "อีเมลสำหรับส่งหลังลงชื่อ" },
    what: { en: "The mail server, the sender address, who may receive, and what was sent.", th: "เซิร์ฟเวอร์อีเมล อีเมลผู้ส่ง ใครรับได้บ้าง และสิ่งที่ส่งไปแล้ว" },
    words: "mail email smtp send sender recipient password outbound อีเมล ส่ง ผู้รับ ผู้ส่ง รหัสผ่าน จดหมาย" },
  { id: "safety", href: "/safety", title: { en: "Pause and daily limits", th: "หยุดชั่วคราวและเพดานรายวัน" },
    what: { en: "Stop the agent at once, and set how much it may spend a day.", th: "หยุดเอเจนต์ทันที และตั้งเพดานค่าใช้จ่ายต่อวัน" },
    words: "pause stop resume limit budget daily spend cost หยุด เพดาน งบ ค่าใช้จ่าย" },
  { id: "policy", href: "/fdia", title: { en: "Your rules (owner policy)", th: "กฎของคุณ (นโยบายเจ้าของ)" },
    what: { en: "Which actions run, ask first or are refused; plan-first.", th: "การกระทำใดทำได้ ต้องถามก่อน หรือห้าม และการแสดงแผนก่อนทำ" },
    words: "fdia policy rule allow ask deny plan first gate นโยบาย กฎ อนุญาต ห้าม แผน" },
  { id: "approvals", href: "/approvals", title: { en: "Approvals and questions", th: "การอนุมัติและคำถาม" },
    what: { en: "Sign or refuse what waits for you, and answer questions.", th: "ลงชื่อหรือปฏิเสธสิ่งที่รอคุณ และตอบคำถาม" },
    words: "approve reject sign pending question อนุมัติ ปฏิเสธ คำถาม รอ" },
  { id: "channels", href: "/channels", title: { en: "Chat channels", th: "ช่องแชต" },
    what: { en: "Telegram, LINE, Slack, email: who may talk to the agent.", th: "Telegram, LINE, Slack, อีเมล: ใครคุยกับเอเจนต์ได้" },
    words: "channel telegram line slack discord whatsapp signal email allowlist pairing ช่อง แชต อีเมล ไลน์" },
  { id: "sovereignty", href: "/sovereignty", title: { en: "Where your data may go", th: "ข้อมูลไปที่ไหนได้บ้าง" },
    what: { en: "Countries and providers your data may be sent to.", th: "ประเทศและผู้ให้บริการที่ข้อมูลส่งไปได้" },
    words: "sovereignty data residency country privacy pdpa อธิปไตย ข้อมูล ประเทศ ความเป็นส่วนตัว" },
  { id: "people", href: "/identity", title: { en: "People and tokens", th: "ผู้ใช้และโทเคน" },
    what: { en: "Who may use the agent, each with their own token.", th: "ใครใช้เอเจนต์ได้ แต่ละคนมีโทเคนของตัวเอง" },
    words: "people person user token owner identity role ผู้ใช้ คน โทเคน เจ้าของ บทบาท" },
  { id: "usage", href: "/usage", title: { en: "Usage and cost", th: "การใช้งานและค่าใช้จ่าย" },
    what: { en: "Tokens, model calls and the estimated cost.", th: "โทเคน การเรียกโมเดล และค่าใช้จ่ายโดยประมาณ" },
    words: "usage cost tokens spend money estimate การใช้งาน ค่าใช้จ่าย โทเคน เงิน" },
  { id: "checkpoints", href: "/checkpoints", title: { en: "Undo a file change", th: "ย้อนการแก้ไฟล์" },
    what: { en: "Put a file back the way it was before the agent wrote it.", th: "คืนไฟล์ให้เหมือนก่อนที่เอเจนต์เขียน" },
    words: "undo rollback checkpoint restore revert ย้อน คืน กู้" },
  { id: "memory", href: "/memory", title: { en: "Memory", th: "ความจำ" },
    what: { en: "What the agent remembers; pin, replace or revoke it.", th: "สิ่งที่เอเจนต์จำ ปักหมุด แทนที่ หรือยกเลิก" },
    words: "memory remember forget pin revoke erase ความจำ จำ ลืม ปักหมุด ลบ" },
];

function norm(s: string): string {
  return s.normalize("NFC").toLowerCase();
}

/** Entries whose title, description or words (either language) contain every word of the query. An empty query returns everything. */
export function searchSettings(query: string): SettingEntry[] {
  const terms = norm(query).split(/\s+/).filter(Boolean);
  if (!terms.length) return SETTINGS;
  return SETTINGS.filter((e) => {
    const hay = norm([e.title.en, e.title.th, e.what.en, e.what.th, e.words].join(" "));
    return terms.every((t) => hay.includes(t));
  });
}
