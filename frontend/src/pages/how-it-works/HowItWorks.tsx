import { motion } from "framer-motion";
import {
  BadgeCheck, Building2, CreditCard, Database, Eye, FileSpreadsheet, Layers, Lock, RefreshCcw, ShieldCheck, Sparkles, Users, UsersRound, Waypoints,
} from "lucide-react";
import type { ReactNode } from "react";
import FlowDiagram, { type FlowEdge, type FlowNode } from "../../components/FlowDiagram";
import { Card, PageHeader } from "../../components/ui";
import { WhereItRuns } from "./WhereItRuns";

const PRIMARY = "hsl(var(--primary))";
const TEAL = "hsl(var(--db-teal))";
const ORANGE = "hsl(var(--db-orange))";
const LAVA = "hsl(var(--db-lava))";
const VIOLET = "hsl(var(--violet))";
const IC = { size: 15 };
const SRC = { w: 214, h: 80 };

const NODES: FlowNode[] = [
  // Lane A — source systems (stacked), landing in bronze
  { id: "workday", x: 16, y: 12, ...SRC, step: 1, title: "Workday", subtitle: "workers · sup orgs · manager chain · cost centres", icon: <Users {...IC} />, accent: ORANGE },
  { id: "sae", x: 16, y: 104, ...SRC, step: 1, title: "Concur SAE", subtitle: "Standard Accounting Extract: reports · entries · allocations", icon: <FileSpreadsheet {...IC} />, accent: ORANGE },
  { id: "dds", x: 16, y: 196, ...SRC, step: 1, title: "Concur DDS", subtitle: "Detail Data Set: itemizations + corporate card feed (our interpretation)", icon: <CreditCard {...IC} />, accent: ORANGE },
  { id: "ade", x: 16, y: 288, ...SRC, step: 1, title: "Concur ADE", subtitle: "Attendee Detail Extract incl. HCP attendees", icon: <UsersRound {...IC} />, accent: ORANGE },
  { id: "appzen", x: 16, y: 380, ...SRC, step: 1, title: "AppZen", subtitle: "AI audit: risk score + flags per entry", icon: <Sparkles {...IC} />, accent: ORANGE },
  // Lane A — medallion + governance
  { id: "bronze", x: 300, y: 156, step: 2, title: "Bronze", subtitle: "as landed · masked + row-filtered", icon: <Layers {...IC} />, accent: PRIMARY },
  { id: "silver", x: 530, y: 156, step: 3, title: "Silver", subtitle: "conformed · USD · current manager chain", icon: <Layers {...IC} />, accent: PRIMARY },
  { id: "gold", x: 760, y: 156, step: 4, title: "Gold", subtitle: "spend fact (allocation grain) · attendees · audit findings · org closure", w: 200, h: 100, icon: <Database {...IC} />, accent: PRIMARY },
  { id: "uc", x: 1000, y: 156, step: 5, title: "Unity Catalog governance", subtitle: "column masks + org-hierarchy row filter on current_user()", w: 200, h: 100, icon: <ShieldCheck {...IC} />, accent: LAVA },
  { id: "app", x: 1000, y: 340, step: 6, title: "This app", subtitle: "on-behalf-of-user SQL · same rule server-side for view as", w: 200, icon: <Eye {...IC} />, accent: VIOLET },
  { id: "users", x: 760, y: 340, step: 7, title: "Users", subtitle: "managers: own + reportees · finance audit: all · PII only with PII_UNMASK", w: 200, h: 100, icon: <BadgeCheck {...IC} />, accent: VIOLET },
  // Lane B — operational state + rebuild
  { id: "lakebase", x: 1000, y: 500, step: 8, title: "Lakebase", subtitle: "dispositions + history · roles · outbox · parity runs", w: 200, icon: <Database {...IC} />, accent: TEAL },
  { id: "job", x: 530, y: 500, step: 9, title: "Medallion job", subtitle: "rebuild silver + gold (admin)", icon: <RefreshCcw {...IC} />, accent: TEAL },
];

const EDGES: FlowEdge[] = [
  { from: "workday", to: "bronze", color: ORANGE, dots: 2 },
  { from: "sae", to: "bronze", color: ORANGE, dots: 2 },
  { from: "dds", to: "bronze", color: ORANGE, dots: 2 },
  { from: "ade", to: "bronze", color: ORANGE, dots: 2 },
  { from: "appzen", to: "bronze", color: ORANGE, dots: 2 },
  { from: "bronze", to: "silver", color: PRIMARY, dots: 2, label: "conform · USD" },
  { from: "silver", to: "gold", color: PRIMARY, dots: 2, label: "allocation grain" },
  { from: "gold", to: "uc", color: LAVA, dots: 2, label: "masks + filter" },
  { from: "uc", to: "app", fromSide: "bottom", toSide: "top", color: LAVA, dots: 3, label: "current_user()" },
  { from: "app", to: "users", fromSide: "left", toSide: "right", color: VIOLET, dots: 2 },
  { from: "app", to: "lakebase", fromSide: "bottom", toSide: "top", color: TEAL, dots: 3, label: "read + write" },
  { from: "job", to: "silver", fromSide: "top", toSide: "bottom", color: TEAL, dots: 2, dashed: true, label: "rebuild" },
];

const STEPS: [string, string, string][] = [
  ["1", "Five sources land", "Workday (workers, supervisory orgs, manager chain, cost centres), Concur SAE, Concur DDS (itemizations + card feed, our interpretation), Concur ADE (attendees incl. HCPs) and AppZen (risk + flags)."],
  ["2–4", "Medallion", "Bronze keeps the extracts as landed (already masked and row-filtered). Silver conforms them to USD with the current manager chain. Gold holds the spend fact at allocation grain, the attendee fact, AppZen findings and the org closure."],
  ["5", "Governed in Unity Catalog", "Column masks hide names, emails, national IDs, bank accounts, addresses, card numbers and NPIs. One row filter keeps a row when its employee is the viewer or anyone below the viewer in Workday, using current_user()."],
  ["6–7", "Queried as you", "The app runs SQL on behalf of the signed-in user, so UC itself decides what comes back: managers see their own and all reportees' spend, FINANCE_AUDIT sees every row, PII only with PII_UNMASK."],
  ["8–9", "Operational state", "Lakebase stores audit dispositions with history, app roles, the notification outbox and parity runs. An admin can rebuild silver and gold with the medallion job."],
];

const WHO: { icon: ReactNode; title: string; body: string }[] = [
  { icon: <Building2 size={16} aria-hidden />, title: "A manager", body: "Sees their own spend plus every reportee at any depth of the Workday supervisory org. Names stay masked." },
  { icon: <ShieldCheck size={16} aria-hidden />, title: "Finance audit (FINANCE_AUDIT)", body: "A UC entitlement that lifts the org filter: every row is visible, PII still masked unless also PII_UNMASK." },
  { icon: <Lock size={16} aria-hidden />, title: "PII (PII_UNMASK)", body: "Only principals holding PII_UNMASK see clear values. The app never unmasks anything itself." },
];

export default function HowItWorks() {
  return (
    <div className="space-y-5">
      <PageHeader icon={<Waypoints size={18} aria-hidden />} title="How It Works"
        subtitle="Workday, Concur (SAE, DDS, ADE) and AppZen merged into one governed spend model. Unity Catalog masks every PII column and filters rows by the Workday org structure, so a manager sees their own and all reportees' spend." />
      <Card className="!p-3 md:!p-4" testId="flow">
        <FlowDiagram nodes={NODES} edges={EDGES} width={1216} height={600} />
      </Card>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5" data-testid="steps">
        {STEPS.map(([n, t, d], i) => (
          <motion.div key={n} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: "easeOut", delay: 0.05 * i }}
            className="glass rounded-xl p-4">
            <div className="font-mono text-ui-2xs font-bold text-primary">STEP {n}</div>
            <div className="mt-0.5 text-ui-sm font-bold">{t}</div>
            <div className="mt-1 text-ui-xs leading-relaxed text-muted-foreground">{d}</div>
          </motion.div>
        ))}
      </div>
      <Card title="Who sees what" subtitle="One rule, enforced by Unity Catalog for live queries and mirrored server-side for admin “View as employee”.">
        <div className="grid gap-3 md:grid-cols-3">
          {WHO.map((w) => (
            <div key={w.title} className="rounded-lg border border-border bg-background/40 p-3">
              <div className="flex items-center gap-2 text-ui-sm font-bold"><span className="text-primary">{w.icon}</span>{w.title}</div>
              <p className="mt-1 text-ui-xs leading-relaxed text-muted-foreground">{w.body}</p>
            </div>
          ))}
        </div>
      </Card>
      <WhereItRuns />
    </div>
  );
}
