import { motion } from "framer-motion";
import { Building2, ChevronDown, ChevronRight, ChevronsDownUp, ChevronsUpDown, FileSearch, MapPin, ShieldAlert, UserRound } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { OrgNode, OrgTree as OrgTreeData } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Masked } from "../../components/Masked";
import { Bar, Button, Card, Chip, EmptyState, ErrorState, PageHeader, PageLoading, cx } from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { int, usd, usdCompact } from "../../lib/format";

function walk(n: OrgNode, f: (n: OrgNode) => void) {
  f(n);
  for (const c of n.children ?? []) walk(c, f);
}

function findNode(root: OrgNode, id: string | null): OrgNode | null {
  if (!id) return null;
  let hit: OrgNode | null = null;
  walk(root, (n) => { if (!hit && n.worker_id === id) hit = n; });
  return hit;
}

function Row({ node, expanded, toggle, selected, onSelect, rootRollup, piiMasked }: {
  node: OrgNode; expanded: Set<string>; toggle: (id: string) => void; selected: string | null; onSelect: (id: string) => void;
  rootRollup: number; piiMasked: boolean;
}) {
  const kids = node.children ?? [];
  const open = expanded.has(node.worker_id);
  const isSel = selected === node.worker_id;
  return (
    <li role="treeitem" aria-expanded={kids.length ? open : undefined} aria-selected={isSel} data-testid={`org-node-${node.worker_id}`}>
      <div className={cx("group flex items-center gap-2 rounded-lg border px-2 py-1.5 transition-colors",
        isSel ? "border-primary/60 bg-primary/10" : "border-transparent hover:bg-muted/50")}
        style={{ marginLeft: Math.min(node.depth, 8) * 18 }}>
        {kids.length ? (
          <button type="button" onClick={() => toggle(node.worker_id)} aria-label={`${open ? "Collapse" : "Expand"} ${node.job_title}`}
            className="grid h-6 w-6 shrink-0 place-items-center rounded text-muted-foreground hover:bg-muted hover:text-foreground">
            {open ? <ChevronDown size={15} aria-hidden /> : <ChevronRight size={15} aria-hidden />}
          </button>
        ) : <span className="h-6 w-6 shrink-0" aria-hidden />}
        <button type="button" onClick={() => onSelect(node.worker_id)} className="grid min-w-0 flex-1 grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_auto] items-center gap-3 text-left md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,0.9fr)_auto]">
          <span className="min-w-0">
            <span className="flex min-w-0 items-center gap-1.5 text-ui-sm font-semibold">
              <Masked value={node.name} force={piiMasked} field="employee.name" />
            </span>
            <span className="block truncate text-ui-2xs text-muted-foreground">{node.job_title} · {node.level_label} · {node.country}</span>
          </span>
          <span className="hidden min-w-0 md:block">
            <Bar value={node.rollup_spend_usd} max={rootRollup} label={`Roll-up spend of ${node.job_title}`} />
            <span className="num mt-0.5 block text-ui-2xs text-muted-foreground">roll-up {usdCompact(node.rollup_spend_usd)} · own {usdCompact(node.own_spend_usd)}</span>
          </span>
          <span className="num text-right text-ui-xs md:hidden">{usdCompact(node.rollup_spend_usd)}</span>
          <span className="hidden items-center justify-end gap-1.5 md:flex">
            <span className="num text-ui-2xs text-muted-foreground">{int(node.rollup_entries)} entries</span>
            {node.high_risk_entries > 0 && <Chip tone="destructive" icon={<ShieldAlert size={10} aria-hidden />}>{int(node.high_risk_entries)}</Chip>}
            {kids.length > 0 && <Chip>{kids.length} direct</Chip>}
          </span>
        </button>
      </div>
      {kids.length > 0 && open && (
        <ul role="group" className="mt-0.5 space-y-0.5">
          {kids.map((c) => (
            <Row key={c.worker_id} node={c} expanded={expanded} toggle={toggle} selected={selected} onSelect={onSelect} rootRollup={rootRollup} piiMasked={piiMasked} />
          ))}
        </ul>
      )}
    </li>
  );
}

function Detail({ node, piiMasked }: { node: OrgNode; piiMasked: boolean }) {
  let people = 0;
  walk(node, () => { people += 1; });
  const facts: [string, string][] = [
    ["Own spend", usd(node.own_spend_usd)],
    ["Roll-up spend", usd(node.rollup_spend_usd)],
    ["Own entries", int(node.own_entries)],
    ["Roll-up entries", int(node.rollup_entries)],
    ["High-risk entries", int(node.high_risk_entries)],
    ["People in this subtree", int(people)],
  ];
  return (
    <motion.div key={node.worker_id} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: "easeOut" }} data-testid="org-detail">
      <div className="flex items-start gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-primary/15 text-primary"><UserRound size={18} aria-hidden /></span>
        <div className="min-w-0">
          <div className="text-ui-md font-bold"><Masked value={node.name} force={piiMasked} field="employee.name" /></div>
          <div className="text-ui-xs text-muted-foreground">{node.job_title}</div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            <Chip tone="primary">{node.level_label}</Chip>
            <Chip icon={<MapPin size={10} aria-hidden />}>{node.country}</Chip>
            <Chip>{node.worker_status}</Chip>
          </div>
        </div>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3">
        {facts.map(([k, v]) => (
          <div key={k}><dt className="text-ui-2xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">{k}</dt><dd className="num text-ui-sm font-semibold">{v}</dd></div>
        ))}
      </dl>
      <dl className="mt-4 space-y-1.5 text-ui-xs">
        <div className="flex gap-2"><dt className="w-28 shrink-0 text-muted-foreground">Worker ID</dt><dd className="font-mono">{node.worker_id}</dd></div>
        <div className="flex gap-2"><dt className="w-28 shrink-0 text-muted-foreground">Supervisory org</dt><dd>{node.org_name}</dd></div>
        <div className="flex gap-2"><dt className="w-28 shrink-0 text-muted-foreground">Cost centre</dt><dd className="font-mono">{node.cost_center_id}</dd></div>
        <div className="flex gap-2"><dt className="w-28 shrink-0 text-muted-foreground">Manager</dt><dd className="font-mono">{node.manager_worker_id ?? "—"}</dd></div>
      </dl>
      <Link to={`/reports?employee_id=${encodeURIComponent(node.worker_id)}`} data-testid="org-detail-reports"
        className="mt-4 inline-flex items-center gap-1.5 rounded-md border border-primary/50 bg-primary/12 px-3 py-1.5 text-ui-sm font-semibold text-primary hover:bg-primary/20">
        <FileSearch size={14} aria-hidden /> Open this person's reports
      </Link>
    </motion.div>
  );
}

export default function OrgTree() {
  const { data, error, loading, reload } = useApi<OrgTreeData>("/api/org/tree");
  usePageMeta(data?.meta);
  const root = data?.root ?? null;
  const allIds = useMemo(() => {
    const ids: string[] = [];
    if (root) walk(root, (n) => { if ((n.children ?? []).length) ids.push(n.worker_id); });
    return ids;
  }, [root]);
  const [expanded, setExpanded] = useState<Set<string> | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const exp = expanded ?? new Set(root ? [root.worker_id] : []);
  const toggle = useCallback((id: string) => {
    setExpanded((cur) => {
      const next = new Set(cur ?? (root ? [root.worker_id] : []));
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }, [root]);

  if (!data && loading) return <PageLoading label="Loading org tree" />;
  if (!data || !root) return <ErrorState detail={error?.detail ?? "The org tree is empty."} onRetry={reload} />;
  const piiMasked = data.meta.pii === "masked";
  const sel = findNode(root, selected) ?? root;

  return (
    <div className="space-y-5">
      <PageHeader icon={<Building2 size={18} aria-hidden />} title="Org Drill-down"
        subtitle={<>The Workday supervisory tree under <b className="text-foreground">{data.meta.scope_label}</b> · {int(data.total_people)} people. Roll-up = own spend plus every reportee in scope; bars are relative to the top of the tree.</>}
        actions={(
          <>
            <Button size="sm" icon={<ChevronsUpDown size={13} aria-hidden />} onClick={() => setExpanded(new Set(allIds))} data-testid="expand-all">Expand all</Button>
            <Button size="sm" icon={<ChevronsDownUp size={13} aria-hidden />} onClick={() => setExpanded(new Set())} data-testid="collapse-all">Collapse all</Button>
          </>
        )} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <Card title="Reportees" subtitle="Click a person for details; use the chevrons to expand a branch.">
          {root ? (
            <ul role="tree" aria-label="Org tree" className="space-y-0.5" data-testid="org-tree">
              <Row node={root} expanded={exp} toggle={toggle} selected={sel.worker_id} onSelect={setSelected} rootRollup={root.rollup_spend_usd} piiMasked={piiMasked} />
            </ul>
          ) : <EmptyState title="No one in scope" />}
        </Card>
        <div className="xl:sticky xl:top-0 xl:self-start">
          <Card title="Person" subtitle="Spend is what your scope lets you see.">
            <Detail node={sel} piiMasked={piiMasked} />
          </Card>
        </div>
      </div>
    </div>
  );
}
