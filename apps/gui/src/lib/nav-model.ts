/**
 * The Desk's menu as data: five groups for the full (Advanced) menu and a short list for Simple mode.
 * Pure (no React), so a node test can check that every page is reachable and listed exactly once.
 */
export type NavKey =
  | "inbox" | "chat" | "sessions" | "team" | "subagents" | "cron" | "library" | "checkpoints"
  | "approvals" | "signatures" | "fdia" | "governance" | "audit" | "safety" | "sovereignty" | "hooks" | "jitna"
  | "memory" | "skills" | "growth" | "learning" | "law" | "forge" | "algorithms" | "experiments"
  | "models" | "usage" | "connect" | "tools" | "channels"
  | "identity"
  | "status";                                   // Status is shown on its own above the groups and is in none of them

export type NavGroupId = "work" | "gates" | "memory" | "connect" | "system";
export type NavItem = { href: string; key: NavKey };
export type NavGroup = { id: NavGroupId; items: NavItem[] };

// Work: what the agent is doing for you. Gates: what stands between the agent and an effect, and the proof afterwards.
// Memory and learning: what it knows and has learned. Connect: where it gets models, tools and messages. System: who may use it.
export const GROUPS: NavGroup[] = [
  { id: "work", items: [
    { href: "/inbox", key: "inbox" }, { href: "/chat", key: "chat" }, { href: "/sessions", key: "sessions" }, { href: "/team", key: "team" }, { href: "/subagents", key: "subagents" },
    { href: "/cron", key: "cron" }, { href: "/library", key: "library" }, { href: "/checkpoints", key: "checkpoints" },
  ] },
  { id: "gates", items: [
    { href: "/approvals", key: "approvals" }, { href: "/signatures", key: "signatures" }, { href: "/fdia", key: "fdia" },
    { href: "/governance", key: "governance" }, { href: "/audit", key: "audit" }, { href: "/safety", key: "safety" },
    { href: "/sovereignty", key: "sovereignty" }, { href: "/hooks", key: "hooks" }, { href: "/jitna", key: "jitna" },
  ] },
  { id: "memory", items: [
    { href: "/memory", key: "memory" }, { href: "/skills", key: "skills" }, { href: "/growth", key: "growth" },
    { href: "/learning", key: "learning" }, { href: "/law", key: "law" }, { href: "/forge", key: "forge" },
    { href: "/algorithms", key: "algorithms" }, { href: "/experiments", key: "experiments" },
  ] },
  { id: "connect", items: [
    { href: "/connect", key: "connect" }, { href: "/llm", key: "models" }, { href: "/usage", key: "usage" }, { href: "/tools", key: "tools" }, { href: "/channels", key: "channels" },
  ] },
  { id: "system", items: [{ href: "/identity", key: "identity" }] },
];

/** What Simple mode shows besides Status: the things a person needs to use the agent and to stay in control of it. Nothing about safety is hidden:
 *  approvals are in the list, and the Inspector on the chat page still shows every gate verdict. */
export const SIMPLE: NavItem[] = [
  { href: "/inbox", key: "inbox" }, { href: "/chat", key: "chat" }, { href: "/sessions", key: "sessions" }, { href: "/team", key: "team" }, { href: "/approvals", key: "approvals" },
  { href: "/memory", key: "memory" }, { href: "/llm", key: "models" },
];

export type DeskMode = "simple" | "advanced";

export function allItems(): NavItem[] {
  return GROUPS.flatMap((g) => g.items);
}

/** The group a path belongs to, or null (Status, Settings and unknown paths belong to none). */
export function groupOf(pathname: string): NavGroupId | null {
  const hit = allItems().find((i) => pathname === i.href || pathname.startsWith(`${i.href}/`));
  if (!hit) return null;
  return GROUPS.find((g) => g.items.includes(hit))?.id ?? null;
}

export function parseMode(value: string | null | undefined): DeskMode {
  return value === "advanced" ? "advanced" : "simple";        // anything else, including nothing saved, is Simple
}

// ---- Round 120O (D2): a rail that stays put on every page, and a context bar beside it that lists every group with every page (nothing folded).
export const STATUS: NavItem = { href: "/", key: "status" };

/** What the rail shows on a wide screen: Status and the Simple-mode pages, with their names under the icons. */
export function railItems(): NavItem[] {
  return [STATUS, ...SIMPLE];
}

/** What the bottom bar shows at phone width, besides "More": what someone in control needs first. */
export const PHONE: NavItem[] = [STATUS, { href: "/inbox", key: "inbox" }, { href: "/chat", key: "chat" }, { href: "/approvals", key: "approvals" }];

/** The context bar: every group with every page; the group that holds the current page comes first. */
export function contextGroups(pathname: string): NavGroup[] {
  const active = groupOf(pathname);
  if (!active) return GROUPS;
  return [...GROUPS.filter((g) => g.id === active), ...GROUPS.filter((g) => g.id !== active)];
}

/** Clicks from any page to `href`: 1 when it is on the always-visible bar, 2 when it is in the context bar (More, then the link), otherwise Infinity. */
export function clicksTo(href: string, surface: "rail" | "phone"): number {
  const bar = surface === "rail" ? railItems() : PHONE;
  if (bar.some((i) => i.href === href)) return 1;
  if (GROUPS.some((g) => g.items.some((i) => i.href === href))) return 2;
  return Infinity;
}

export const CONTEXT_KEY = "delentia-desk-context";

/** Whether the context bar starts open: a saved choice wins; otherwise open in Advanced, closed in Simple. */
export function contextOpenByDefault(mode: DeskMode, saved: string | null | undefined): boolean {
  if (saved === "open") return true;
  if (saved === "closed") return false;
  return mode === "advanced";
}
