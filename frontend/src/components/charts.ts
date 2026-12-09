// Recharts styling from the design tokens (the same colours in light and dark, because they read CSS variables).
export const C = {
  primary: "hsl(var(--primary))",
  risk: "hsl(var(--destructive))",
  warning: "hsl(var(--warning))",
  info: "hsl(var(--info))",
  teal: "hsl(var(--db-teal))",
  violet: "hsl(var(--violet))",
  grid: "hsl(var(--border))",
  axis: "hsl(var(--muted-foreground))",
};

export const axisProps = { stroke: C.axis, tick: { fill: C.axis, fontSize: 11 }, tickLine: false, axisLine: false } as const;

export const tooltipProps = {
  contentStyle: {
    background: "hsl(var(--popover))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12,
    color: "hsl(var(--popover-foreground))",
  },
  labelStyle: { color: "hsl(var(--foreground))", fontWeight: 700 },
  itemStyle: { color: "hsl(var(--foreground))" },
  cursor: { fill: "hsl(var(--muted) / 0.5)" },
} as const;
