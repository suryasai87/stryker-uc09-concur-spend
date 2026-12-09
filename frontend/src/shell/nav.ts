import type { LucideIcon } from "lucide-react";
import { BellRing, Building2, FileSearch, LayoutDashboard, Network, ScrollText, ShieldCheck, UserCog, Waypoints } from "lucide-react";

export interface NavItem { path: string; label: string; icon: LucideIcon; adminOnly?: boolean }

/** Sidebar order — How It Works is first and the default route. */
export const NAV: NavItem[] = [
  { path: "/", label: "How It Works", icon: Waypoints },
  { path: "/overview", label: "Spend Overview", icon: LayoutDashboard },
  { path: "/org", label: "Org Drill-down", icon: Building2 },
  { path: "/reports", label: "Report Explorer", icon: FileSearch },
  { path: "/audit", label: "AppZen Audit Queue", icon: ScrollText },
  { path: "/outbox", label: "Outbox", icon: BellRing },
  { path: "/governance", label: "Governance", icon: ShieldCheck },
  { path: "/data-model", label: "Data Model", icon: Network },
  { path: "/admin", label: "Admin", icon: UserCog, adminOnly: true },
];

export const SIDEBAR_KEY = "uc09.sidebarCollapsed";

export function isActive(itemPath: string, pathname: string): boolean {
  if (itemPath === "/") return pathname === "/";
  return pathname === itemPath || pathname.startsWith(`${itemPath}/`);
}
