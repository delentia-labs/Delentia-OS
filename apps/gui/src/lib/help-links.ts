/**
 * Round 120O (D5): what the Help panel links to. Guides are files in docs/demo/ that exist in both _TH and _EN form (a node test checks the files).
 * Links open on GitHub; nothing is sent from the Desk.
 */
export const REPO = "https://github.com/delentia-labs/Delentia-OS";

export type Guide = { file: string; title: { en: string; th: string } };

export const GUIDES: Guide[] = [
  { file: "WHAT_IS_DELENTIA", title: { en: "What Delentia is", th: "Delentia คืออะไร" } },
  { file: "QUICKSTART", title: { en: "Quick start", th: "เริ่มใช้งานเร็ว" } },
  { file: "YOUR_DATA", title: { en: "Your data: where it is, backup, erase", th: "ข้อมูลของคุณ: อยู่ที่ไหน สำรอง ลบ" } },
  { file: "FIRST_APPROVER", title: { en: "The first approver", th: "ผู้อนุมัติคนแรก" } },
  { file: "APPROVE_WITH_DEVICE", title: { en: "Approve with a device", th: "อนุมัติด้วยอุปกรณ์" } },
  { file: "LOCAL_MODELS", title: { en: "Local models", th: "โมเดลในเครื่อง" } },
  { file: "UPDATES", title: { en: "Updates", th: "การอัปเดต" } },
];

export function guideUrl(g: Guide, lang: "th" | "en"): string {
  return `${REPO}/blob/main/docs/demo/${g.file}_${lang === "th" ? "TH" : "EN"}.md`;
}

export const CHANGELOG_URL = `${REPO}/blob/main/CHANGELOG.md`;
export const REPORT_URL = `${REPO}/issues/new/choose`;
