import type { Tone } from "../../components/ui";

export function statusTone(s: string | null | undefined): Tone {
  const v = (s ?? "").toLowerCase();
  if (/(reject|sent back|returned|fail|declin)/.test(v)) return "destructive";
  if (/(approved|paid|processed|complete|extracted)/.test(v)) return "success";
  if (/(pending|submitted|review|progress|await|not paid|unpaid)/.test(v)) return "warning";
  return "neutral";
}
