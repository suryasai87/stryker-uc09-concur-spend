// Unity Catalog column masks return values like "J*** D***", "****@stryker.com" or "**** **** **** 4242".
// A value is shown as masked when it contains "***" (which also covers "****"), or when the API lists its field in
// `masked_fields` (detail payloads), or when the page knows the response carried masked PII for a PII column.
export const MASK_TOOLTIP = "Masked by Unity Catalog column mask";

export function looksMasked(v: unknown): boolean {
  return typeof v === "string" && v.includes("***");
}

/** `field` matches "employee.name" exactly, or a list entry like "attendees.attendee_name" for any attendee row. */
export function isMaskedField(field: string | undefined, maskedFields: readonly string[] | undefined): boolean {
  if (!field || !maskedFields?.length) return false;
  return maskedFields.includes(field);
}

export function isMasked(value: unknown, field?: string, maskedFields?: readonly string[]): boolean {
  return looksMasked(value) || isMaskedField(field, maskedFields);
}
