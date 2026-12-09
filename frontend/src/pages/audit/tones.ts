import type { Tone } from "../../components/ui";

export function findingStatusTone(s: string | null | undefined): Tone {
  switch (s) {
    case "OPEN": return "warning";
    case "APPROVED": return "success";
    case "FLAGGED": return "violet";
    case "RECOVERY": return "destructive";
    default: return "neutral";
  }
}

export function actionTone(a: string): Tone {
  return a === "RECOVER" ? "destructive" : a === "REVIEW" ? "warning" : a === "APPROVE" ? "success" : "neutral";
}
