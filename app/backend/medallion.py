"""Medallion build + Unity Catalog governance for UC09 (bronze -> silver -> gold, masks, row filters).

Runs the SAME ordered SQL plan from two places:
  * locally (scripts/seed_uc.py) through the SQL Statement Execution API as the deployer;
  * in the serverless job `stryker-uc09-concur-spend-medallion` through `spark.sql`.

Reading masked / row-filtered bronze would corrupt silver, so the build elevates its own identity with a
time-boxed PIPELINE entitlement (just-in-time, 20 min expiry, recorded in the Delta history of
sec_entitlement) and removes it in a `finally` block. Outside that window the deployer is an ordinary
leader: masked PII and org-scoped rows.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Callable, Iterable

from . import catalog_model as cm
from .synth import COMPLIANCE_DIRECTOR_ID, Bundle, persona_principal

SqlFn = Callable[[str], list]  # executes one statement, returns rows (list of lists)


# ------------------------------------------------------------------------------------------ literals
def lit(v, typ: str) -> str:
    """Spark SQL literal. Strings use backslash escaping (Spark treats '' as concatenation, not an escape)."""
    if v is None:
        return "NULL"
    t = typ.upper()
    if t == "BOOLEAN":
        return "true" if v else "false"
    if t in ("INT", "BIGINT"):
        return str(int(v))
    if t.startswith("DECIMAL") or t in ("DOUBLE", "FLOAT"):
        return f"CAST({Decimal(str(v))} AS {t})"
    if t == "DATE":
        return f"DATE'{v.isoformat() if isinstance(v, date) else v}'"
    if t == "TIMESTAMP":
        return f"TIMESTAMP'{v.isoformat(sep=' ') if isinstance(v, datetime) else v}'"
    s = str(v).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{s}'"


def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


# ------------------------------------------------------------------------------------------ DDL
def table_ddl(fq: str, t: cm.Table) -> list[str]:
    cols = ",\n  ".join(f"{c.name} {c.type} COMMENT '{esc(c.comment)}'" for c in t.columns)
    out = [f"CREATE TABLE IF NOT EXISTS {fq}.{t.name} (\n  {cols}\n) COMMENT '{esc(t.comment)}'"]
    out.append(f"COMMENT ON TABLE {fq}.{t.name} IS '{esc(t.comment)}'")
    return out


def table_tags_sql(fq: str, t: cm.Table) -> list[str]:
    tags = {"uc09_layer": t.layer, "uc09_domain": t.domain}
    if t.source_system:
        tags["uc09_source_system"] = t.source_system
    if t.masked_columns:
        tags["uc09_contains_pii"] = "true"
    body = ", ".join(f"'{k}' = '{esc(v)}'" for k, v in tags.items())
    return [f"ALTER TABLE {fq}.{t.name} SET TAGS ({body})"]


def governance_attach_sql(fq: str, t: cm.Table) -> list[str]:
    out = []
    for c in t.masked_columns:
        out.append(f"ALTER TABLE {fq}.{t.name} ALTER COLUMN {c.name} SET MASK {fq}.{c.mask}")
    if t.row_filter:
        out.append(f"ALTER TABLE {fq}.{t.name} SET ROW FILTER {fq}.{cm.RLS_FUNCTION} ON (employee_id)")
    return out


def functions_sql(fq: str) -> list[str]:
    """UC SQL functions: entitlement helpers, the org-scope rule, the row filter and the column masks."""
    pv = f"{fq}.pii_visible()"
    f = [
        f"""CREATE OR REPLACE FUNCTION {fq}.principal_has_entitlement(p STRING, ent STRING)
RETURNS BOOLEAN
COMMENT 'TRUE when principal p holds an unexpired UC09 data entitlement (sec_entitlement)'
RETURN EXISTS (SELECT 1 FROM {fq}.sec_entitlement e
               WHERE e.principal = lower(p) AND e.entitlement = ent
                 AND (e.expires_at IS NULL OR e.expires_at > current_timestamp()))""",
        f"""CREATE OR REPLACE FUNCTION {fq}.pii_visible()
RETURNS BOOLEAN
COMMENT 'TRUE when the CURRENT principal may see clear PII: PII_UNMASK, or the time-boxed PIPELINE build elevation'
RETURN {fq}.principal_has_entitlement(current_user(), 'PII_UNMASK')
    OR {fq}.principal_has_entitlement(current_user(), 'PIPELINE')""",
        f"""CREATE OR REPLACE FUNCTION {fq}.in_org_scope(p STRING, emp STRING)
RETURNS BOOLEAN
COMMENT 'Workday org rule: principal p maps (sec_principal_map) to a worker who IS emp or is an ancestor of emp at any depth (gold_org_closure)'
RETURN EXISTS (SELECT 1 FROM {fq}.sec_principal_map m WHERE m.principal = lower(p) AND m.worker_id = emp)
    OR EXISTS (SELECT 1 FROM {fq}.sec_principal_map m JOIN {fq}.gold_org_closure c ON c.ancestor_worker_id = m.worker_id
               WHERE m.principal = lower(p) AND c.descendant_worker_id = emp)""",
        f"""CREATE OR REPLACE FUNCTION {fq}.can_principal_see(p STRING, emp STRING)
RETURNS BOOLEAN
COMMENT 'Row visibility for principal p: FINANCE_AUDIT or PIPELINE see all rows, everyone else only their own + all reportees spend'
RETURN {fq}.principal_has_entitlement(p, 'FINANCE_AUDIT')
    OR {fq}.principal_has_entitlement(p, 'PIPELINE')
    OR {fq}.in_org_scope(p, emp)""",
        f"""CREATE OR REPLACE FUNCTION {fq}.{cm.RLS_FUNCTION}(employee_id STRING)
RETURNS BOOLEAN
COMMENT 'ROW FILTER attached ON (employee_id) to every spend table: can_principal_see(current_user(), employee_id)'
RETURN {fq}.can_principal_see(current_user(), employee_id)""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_person_name(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for names: initials only (M*** K***) unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v
            ELSE array_join(transform(filter(split(trim(v), ' '), w -> w <> ''), w -> concat(upper(left(w, 1)), '***')), ' ') END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_email(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for emails: local part hidden, domain kept, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v
            ELSE concat(left(v, 1), '***@', substring_index(v, '@', -1)) END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_national_id(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for national / tax ids: last 4 only, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v
            ELSE concat('***-**-', right(regexp_replace(v, '[^0-9A-Za-z]', ''), 4)) END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_bank_account(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for bank accounts / IBAN: country prefix + last 4, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v
            ELSE concat(left(v, 2), ' **** **** ', right(regexp_replace(v, '[^0-9A-Za-z]', ''), 4)) END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_card_number(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for card PANs (PCI): last 4 only, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v ELSE concat('**** **** **** ', right(v, 4)) END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_address(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for home addresses / postal codes: fully redacted, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v ELSE '*** REDACTED ***' END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_phone(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for phone numbers: last 4 only, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v ELSE concat('*** *** ', right(v, 4)) END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_dob(v DATE)
RETURNS DATE
COMMENT 'COLUMN MASK for date of birth: truncated to 1 January of the birth year, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v ELSE make_date(year(v), 1, 1) END""",
        f"""CREATE OR REPLACE FUNCTION {fq}.mask_hcp_id(v STRING)
RETURNS STRING
COMMENT 'COLUMN MASK for HCP NPI / licence numbers: last 4 only, unless pii_visible()'
RETURN CASE WHEN v IS NULL THEN NULL WHEN {pv} THEN v ELSE concat('******', right(v, 4)) END""",
    ]
    return f


def stamp(stmt: str) -> tuple[str, str, str]:
    """(function name, ddl hash, statement with the hash appended to its COMMENT)."""
    name = re.search(r"FUNCTION \S+?\.(\w+)\(", stmt).group(1)
    h = hashlib.sha256(stmt.encode()).hexdigest()[:12]
    return name, h, re.sub(r"COMMENT '((?:[^'\\]|\\.)*)'", lambda m: f"COMMENT '{m.group(1)} [ddl:{h}]'", stmt, count=1)


def apply_functions(sql: SqlFn, catalog: str, schema: str, fq: str) -> list[str]:
    """Create / replace only the functions whose definition changed (replacing drops EXECUTE grants)."""
    try:
        existing = {r[0]: (r[1] or "") for r in sql(
            f"SELECT routine_name, comment FROM {catalog}.information_schema.routines WHERE routine_schema = '{schema}'")}
    except Exception:  # noqa: BLE001
        existing = {}
    replaced = []
    for st in functions_sql(fq):
        name, h, stamped = stamp(st)
        if f"[ddl:{h}]" in existing.get(name, ""):
            continue
        sql(stamped)
        replaced.append(name)
    return replaced


# ------------------------------------------------------------------------------------------ bronze load
def bronze_insert_sql(fq: str, t: cm.Table, rows: list[dict]) -> str:
    vals = []
    for r in rows:
        vals.append("(" + ", ".join(lit(r.get(c.name), c.type) for c in t.columns) + ")")
    return f"INSERT OVERWRITE TABLE {fq}.{t.name} VALUES\n" + ",\n".join(vals)


# ------------------------------------------------------------------------------------------ silver / gold
def transform_sql(fq: str) -> list[tuple[str, str]]:
    s = fq
    return [
        ("silver_worker", f"""INSERT OVERWRITE TABLE {s}.silver_worker
WITH ch AS (
  SELECT worker_id, manager_worker_id, effective_from, change_reason,
         row_number() OVER (PARTITION BY worker_id ORDER BY effective_from DESC) AS rn
  FROM {s}.bronze_workday_manager_chain),
cur AS (SELECT * FROM ch WHERE rn = 1),
prev AS (SELECT worker_id, manager_worker_id AS prev_mgr FROM ch WHERE rn = 2)
SELECT w.worker_id,
       w.preferred_name,
       lower(w.work_email),
       w.national_id, w.national_id_type, w.date_of_birth,
       concat_ws(', ', w.home_address_line, w.home_postal_code, w.home_city),
       w.bank_account_iban, w.mobile_phone, w.job_title,
       CAST(left(w.management_level, 1) AS INT),
       concat('L', left(w.management_level, 1), ' · ', trim(substring_index(w.management_level, '-', -1))),
       w.job_family, w.location, w.country_code, w.hire_date, w.termination_date, w.worker_status,
       w.supervisory_org_id, o.org_name, o.division, w.cost_center_id, w.pay_currency,
       cur.manager_worker_id, cur.effective_from,
       CASE WHEN cur.change_reason IN ('Reorg', 'Transfer') THEN prev.prev_mgr END,
       EXISTS (SELECT 1 FROM cur c2 WHERE c2.manager_worker_id = w.worker_id)
FROM {s}.bronze_workday_worker w
LEFT JOIN cur ON cur.worker_id = w.worker_id
LEFT JOIN prev ON prev.worker_id = w.worker_id
LEFT JOIN {s}.bronze_workday_supervisory_org o ON o.supervisory_org_id = w.supervisory_org_id"""),
        ("gold_org_closure", f"""INSERT OVERWRITE TABLE {s}.gold_org_closure
WITH RECURSIVE edges AS (
  SELECT worker_id AS child, manager_worker_id AS parent FROM {s}.silver_worker WHERE manager_worker_id IS NOT NULL),
clo (ancestor_worker_id, descendant_worker_id, depth) AS (
  SELECT parent, child, 1 FROM edges
  UNION ALL
  SELECT e.parent, c.descendant_worker_id, c.depth + 1 FROM clo c JOIN edges e ON e.child = c.ancestor_worker_id
)
SELECT ancestor_worker_id, descendant_worker_id, CAST(depth AS INT) FROM clo"""),
        ("silver_supervisory_org", f"""INSERT OVERWRITE TABLE {s}.silver_supervisory_org
SELECT o.supervisory_org_id, o.org_name, o.parent_org_id, o.org_manager_worker_id, o.division, o.region,
       CAST(coalesce((SELECT max(c.depth) FROM {s}.gold_org_closure c
                      WHERE c.descendant_worker_id = o.org_manager_worker_id), 0) AS INT)
FROM {s}.bronze_workday_supervisory_org o"""),
        ("silver_cost_center", f"""INSERT OVERWRITE TABLE {s}.silver_cost_center
SELECT cost_center_id, cost_center_code, cost_center_name, company_code, country_code, currency, functional_area
FROM {s}.bronze_workday_cost_center"""),
        ("silver_expense_entry", f"""INSERT OVERWRITE TABLE {s}.silver_expense_entry
WITH att AS (
  SELECT entry_id, sum(attendee_count) AS heads, sum(CASE WHEN attendee_type = 'HCP' THEN attendee_count ELSE 0 END) AS hcp_heads
  FROM {s}.bronze_concur_ade_attendee GROUP BY entry_id),
itm AS (
  SELECT entry_id, sum(amount) AS item_total, sum(CASE WHEN is_personal THEN amount ELSE 0 END) AS personal_amt
  FROM {s}.bronze_concur_dds_itemization GROUP BY entry_id)
SELECT e.entry_id, e.report_id, e.employee_id, e.expense_type_code, e.expense_type_name, p.expense_category,
       e.transaction_date, date_format(e.transaction_date, 'yyyy-MM'), e.vendor_name, e.vendor_city, e.vendor_country,
       e.transaction_amount, e.transaction_currency,
       CAST(round(e.transaction_amount * fx.rate_to_usd, 2) AS DECIMAL(12,2)),
       CAST(round(e.approved_amount * fxr.rate_to_usd, 2) AS DECIMAL(12,2)),
       CASE e.payment_type_code WHEN 'CASH' THEN 'Cash' WHEN 'IBCP' THEN 'Corporate Card' ELSE 'Company Paid' END,
       e.card_transaction_id, e.receipt_status,
       (e.receipt_status LIKE 'Missing%' AND p.receipt_required_over_usd IS NOT NULL
        AND e.transaction_amount * fx.rate_to_usd > p.receipt_required_over_usd),
       e.is_personal,
       CAST(coalesce(att.heads, 0) AS INT), CAST(coalesce(att.hcp_heads, 0) AS INT),
       CAST(itm.item_total AS DECIMAL(12,2)),
       CAST(round(coalesce(itm.personal_amt, 0) * fx.rate_to_usd, 2) AS DECIMAL(12,2)),
       CASE WHEN itm.item_total IS NULL THEN NULL ELSE abs(itm.item_total - e.transaction_amount) < 0.01 END,
       datediff(r.report_submit_date, e.transaction_date),
       dayofweek(e.transaction_date) IN (1, 7),
       e.business_purpose
FROM {s}.bronze_concur_sae_entry e
JOIN {s}.bronze_concur_sae_report r ON r.report_id = e.report_id
LEFT JOIN {s}.ref_fx_rate fx ON fx.currency = e.transaction_currency
LEFT JOIN {s}.ref_fx_rate fxr ON fxr.currency = r.reimbursement_currency
LEFT JOIN {s}.ref_expense_policy p ON p.expense_type_code = e.expense_type_code
LEFT JOIN att ON att.entry_id = e.entry_id
LEFT JOIN itm ON itm.entry_id = e.entry_id"""),
        ("silver_expense_report", f"""INSERT OVERWRITE TABLE {s}.silver_expense_report
SELECT r.report_id, r.employee_id, concat(r.employee_first_name, ' ', r.employee_last_name), r.report_name, r.report_purpose,
       r.report_submit_date, r.report_start_date, r.report_end_date,
       CASE r.approval_status_code WHEN 'A_APPR' THEN 'Approved' WHEN 'A_PEND' THEN 'Pending Approval'
            WHEN 'A_RESU' THEN 'Sent Back' ELSE 'Approved - In Accounting' END,
       r.payment_status, r.pending_since, r.reimbursement_currency, r.report_total_posted,
       CAST((SELECT sum(e.amount_usd) FROM {s}.silver_expense_entry e WHERE e.report_id = r.report_id) AS DECIMAL(12,2)),
       CAST((SELECT count(*) FROM {s}.silver_expense_entry e WHERE e.report_id = r.report_id) AS INT),
       r.approver_employee_id, r.policy_name, r.sae_batch_id
FROM {s}.bronze_concur_sae_report r"""),
        ("silver_expense_allocation", f"""INSERT OVERWRITE TABLE {s}.silver_expense_allocation
WITH a AS (
  SELECT al.*, en.amount_usd AS entry_usd,
         row_number() OVER (PARTITION BY al.entry_id ORDER BY al.allocation_id) AS rn,
         count(*) OVER (PARTITION BY al.entry_id) AS n,
         round(en.amount_usd * al.allocation_pct / 100, 2) AS raw_usd
  FROM {s}.bronze_concur_sae_allocation al
  JOIN {s}.silver_expense_entry en ON en.entry_id = al.entry_id),
b AS (
  SELECT *, coalesce(sum(raw_usd) OVER (PARTITION BY entry_id ORDER BY rn ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS prior_usd
  FROM a)
SELECT allocation_id, entry_id, report_id, employee_id, cost_center_id, allocation_pct,
       CAST(CASE WHEN rn = n THEN entry_usd - prior_usd ELSE raw_usd END AS DECIMAL(12,2)),
       gl_account, project_code
FROM b"""),
        ("silver_expense_attendee", f"""INSERT OVERWRITE TABLE {s}.silver_expense_attendee
SELECT a.attendee_row_id, a.entry_id, a.report_id, a.employee_id, a.attendee_id,
       CASE a.attendee_type WHEN 'HCP' THEN 'Healthcare Professional' WHEN 'BUSGUEST' THEN 'Business Guest'
            WHEN 'GOVOFF' THEN 'Government Official' ELSE 'Employee' END,
       a.attendee_type = 'HCP',
       concat(a.attendee_first_name, ' ', a.attendee_last_name), a.attendee_title, a.company_or_institution,
       a.hcp_npi, a.hcp_specialty, a.attendee_country,
       CAST(round(a.attendee_amount * fx.rate_to_usd, 2) AS DECIMAL(12,2)), a.attendee_count
FROM {s}.bronze_concur_ade_attendee a
LEFT JOIN {s}.ref_fx_rate fx ON fx.currency = a.currency"""),
        ("silver_expense_itemization", f"""INSERT OVERWRITE TABLE {s}.silver_expense_itemization
SELECT i.itemization_id, i.entry_id, i.report_id, i.employee_id, i.itemization_type, i.itemization_date, i.amount, i.currency,
       CAST(round(i.amount * fx.rate_to_usd, 2) AS DECIMAL(12,2)), i.is_personal
FROM {s}.bronze_concur_dds_itemization i
LEFT JOIN {s}.ref_fx_rate fx ON fx.currency = i.currency"""),
        ("silver_card_transaction", f"""INSERT OVERWRITE TABLE {s}.silver_card_transaction
SELECT c.card_transaction_id, c.employee_id, initcap(c.cardholder_name), c.card_number, c.card_program, c.transaction_date,
       c.merchant_name, c.merchant_category_code, c.merchant_country,
       CAST(round(c.original_amount * fx.rate_to_usd, 2) AS DECIMAL(12,2)),
       c.transaction_status, c.matched_entry_id, c.matched_entry_id IS NOT NULL,
       CASE WHEN c.matched_entry_id IS NULL
            THEN datediff((SELECT max(sae_extract_date) FROM {s}.bronze_concur_sae_report), c.transaction_date) END
FROM {s}.bronze_concur_dds_card_transaction c
LEFT JOIN {s}.ref_fx_rate fx ON fx.currency = c.original_currency"""),
        ("silver_appzen_finding", f"""INSERT OVERWRITE TABLE {s}.silver_appzen_finding
SELECT audit_id, entry_id, report_id, employee_id, audited_at, risk_score, risk_level,
       array_join(filter(split(flags, '[|]'), x -> x <> ''), ','),
       CAST(size(filter(split(flags, '[|]'), x -> x <> '')) AS INT),
       flag_details, recommended_action, potential_recovery_usd, model_version
FROM {s}.bronze_appzen_audit_result"""),
        ("gold_spend_fact", f"""INSERT OVERWRITE TABLE {s}.gold_spend_fact
SELECT a.allocation_id, a.entry_id, a.report_id, a.employee_id, w.full_name, w.job_title, w.management_level, w.country_code,
       w.supervisory_org_id, w.org_name, w.manager_worker_id, a.cost_center_id, cc.cost_center_name,
       e.expense_type_name, e.expense_category, e.transaction_date, e.transaction_month, e.vendor_name, e.vendor_country,
       e.payment_type, r.approval_status, e.receipt_status, a.allocation_pct, a.allocated_amount_usd, e.amount_usd,
       e.attendee_count, e.hcp_attendee_count, f.risk_score, f.risk_level, f.flags,
       (coalesce(e.receipt_missing, false) OR coalesce(e.personal_itemized_usd, 0) > 0
        OR coalesce(e.itemization_reconciles, true) = false OR coalesce(f.risk_level, 'LOW') <> 'LOW'),
       (e.hcp_attendee_count > 0 OR coalesce(p.hcp_reportable, false))
FROM {s}.silver_expense_allocation a
JOIN {s}.silver_expense_entry e ON e.entry_id = a.entry_id
JOIN {s}.silver_expense_report r ON r.report_id = a.report_id
JOIN {s}.silver_worker w ON w.worker_id = a.employee_id
LEFT JOIN {s}.silver_cost_center cc ON cc.cost_center_id = a.cost_center_id
LEFT JOIN {s}.silver_appzen_finding f ON f.entry_id = a.entry_id
LEFT JOIN {s}.ref_expense_policy p ON p.expense_type_code = e.expense_type_code"""),
        ("gold_attendee_spend", f"""INSERT OVERWRITE TABLE {s}.gold_attendee_spend
SELECT t.attendee_row_id, t.entry_id, t.report_id, t.employee_id, t.attendee_name, t.attendee_type, t.is_hcp, t.institution,
       t.hcp_npi, t.attendee_country, e.transaction_date, e.expense_type_name,
       CAST(round(t.attendee_amount_usd / greatest(t.attendee_count, 1), 2) AS DECIMAL(12,2)),
       p.per_attendee_cap_usd,
       coalesce(e.amount_usd / greatest(e.attendee_count, 1) > p.per_attendee_cap_usd, false)
FROM {s}.silver_expense_attendee t
JOIN {s}.silver_expense_entry e ON e.entry_id = t.entry_id
LEFT JOIN {s}.ref_expense_policy p ON p.expense_type_code = e.expense_type_code"""),
        ("gold_audit_finding", f"""INSERT OVERWRITE TABLE {s}.gold_audit_finding
SELECT f.entry_id, f.audit_id, f.report_id, f.employee_id, w.full_name, w.manager_worker_id, e.expense_type_name, e.vendor_name,
       e.transaction_date, e.amount_usd, f.risk_score, f.risk_level, f.flags, f.flag_details, f.recommended_action,
       f.potential_recovery_usd, f.audited_at
FROM {s}.silver_appzen_finding f
JOIN {s}.silver_expense_entry e ON e.entry_id = f.entry_id
JOIN {s}.silver_worker w ON w.worker_id = f.employee_id"""),
        ("sec_principal_map", f"""INSERT OVERWRITE TABLE {s}.sec_principal_map
SELECT lower(work_email), worker_id, 'WORKDAY_WORK_EMAIL (active workers)', current_timestamp()
FROM {s}.bronze_workday_worker WHERE worker_status <> 'Terminated'"""),
    ]


def entitlement_seed_sql(fq: str, app_sp_client_id: str | None, deployer_email: str) -> list[str]:
    """Seed entitlements only if absent (never clobber changes made later by admins)."""
    rows = [
        (persona_principal(COMPLIANCE_DIRECTOR_ID, deployer_email), "PII_UNMASK",
         "Director, Finance Compliance & T&E Audit: investigates AppZen findings with clear PII"),
        (persona_principal(COMPLIANCE_DIRECTOR_ID, deployer_email), "FINANCE_AUDIT",
         "Director, Finance Compliance & T&E Audit: audits spend across the division"),
    ]
    if app_sp_client_id:
        rows.append((app_sp_client_id.lower(), "FINANCE_AUDIT",
                     "App service principal: reads all rows MASKED; the app applies the same org rule server-side (app_rule / view_as)"))
    vals = ",\n".join(f"('{esc(p)}', '{e}', '{esc(r)}')" for p, e, r in rows)
    return [f"""MERGE INTO {fq}.sec_entitlement t
USING (SELECT * FROM VALUES {vals} AS v(principal, entitlement, reason)) s
ON t.principal = s.principal AND t.entitlement = s.entitlement
WHEN NOT MATCHED THEN INSERT (principal, entitlement, reason, granted_by, granted_at, expires_at)
VALUES (s.principal, s.entitlement, s.reason, current_user(), current_timestamp(), NULL)"""]


def elevate_sql(fq: str, run_label: str) -> list[str]:
    return [
        f"DELETE FROM {fq}.sec_entitlement WHERE principal = lower(current_user()) AND entitlement = 'PIPELINE'",
        f"""INSERT INTO {fq}.sec_entitlement VALUES (lower(current_user()), 'PIPELINE',
'Time-boxed medallion build elevation ({esc(run_label)}); removed when the build ends', current_user(), current_timestamp(),
current_timestamp() + INTERVAL 20 MINUTES)""",
    ]


def release_sql(fq: str) -> list[str]:
    return [f"DELETE FROM {fq}.sec_entitlement WHERE principal = lower(current_user()) AND entitlement = 'PIPELINE'"]


# ------------------------------------------------------------------------------------------ plan
def build(sql: SqlFn, fq: str, bundle: Bundle | None, app_sp_client_id: str | None, run_label: str,
          reseed_bronze: bool, log: Callable[[str], None] = print, grants_to: Iterable[str] = ()) -> dict:
    """Execute the ordered build. Returns {table: row_count}."""
    catalog, schema = fq.split(".")
    sql(f"CREATE SCHEMA IF NOT EXISTS {fq} COMMENT 'Stryker UC09: Workday + Concur (SAE, DDS, ADE) + AppZen spend medallion; PII masked and rows filtered by Workday org hierarchy in Unity Catalog'")
    # 1. security + closure tables first (functions reference them), then functions, then everything else
    first = [cm.BY_NAME["sec_entitlement"], cm.BY_NAME["sec_principal_map"], cm.BY_NAME["gold_org_closure"]]
    for t in first:
        for st in table_ddl(fq, t):
            sql(st)
    replaced = apply_functions(sql, catalog, schema, fq)
    for g in grants_to:  # CREATE OR REPLACE resets a function's grants: re-grant right away, not at the end
        for fn in replaced:
            sql(f"GRANT EXECUTE ON FUNCTION {fq}.{fn} TO `{g}`")
    log(f"functions ready ({len(replaced)} replaced)")
    for t in cm.ALL_TABLES:
        if t in first:
            continue
        for st in table_ddl(fq, t):
            sql(st)
    for t in cm.ALL_TABLES:
        for st in table_tags_sql(fq, t):
            sql(st)
    for t in cm.ALL_TABLES:
        for st in governance_attach_sql(fq, t):
            sql(st)
    log("tables + masks + row filters attached")
    # 2. just-in-time elevation for the build identity
    for st in elevate_sql(fq, run_label):
        sql(st)
    try:
        if reseed_bronze:
            if bundle is None:
                raise ValueError("reseed_bronze requires a synthetic bundle")
            for name, rows in bundle.tables.items():
                sql(bronze_insert_sql(fq, cm.BY_NAME[name], rows))
                log(f"loaded {name}: {len(rows)}")
        for name, st in transform_sql(fq):
            sql(st)
            log(f"built {name}")
        if bundle is not None:
            for st in entitlement_seed_sql(fq, app_sp_client_id, bundle.deployer_email):
                sql(st)
        for g in grants_to:
            for st in grant_sql(catalog, fq, g):
                sql(st)
        counts = {}
        for t in cm.ALL_TABLES:
            counts[t.name] = int(sql(f"SELECT count(*) FROM {fq}.{t.name}")[0][0])
        return counts
    finally:
        for st in release_sql(fq):
            sql(st)
        log("PIPELINE elevation released")


def grant_sql(catalog: str, fq: str, principal: str) -> list[str]:
    """App SP: USE + SELECT only (no MODIFY: UC entitlement changes run on behalf of the admin)."""
    p = f"`{principal}`"
    out = [f"GRANT USE CATALOG ON CATALOG {catalog} TO {p}", f"GRANT USE SCHEMA ON SCHEMA {fq} TO {p}"]
    for t in cm.ALL_TABLES:  # masked + (FINANCE_AUDIT) all rows; bronze too so the ER counts / info_schema are complete
        out.append(f"GRANT SELECT ON TABLE {fq}.{t.name} TO {p}")
    # EXECUTE: the governance page calls the mask functions on sample values and the parity check calls can_principal_see
    for fn in FUNCTION_NAMES:
        out.append(f"GRANT EXECUTE ON FUNCTION {fq}.{fn} TO {p}")
    return out


FUNCTION_NAMES = ["principal_has_entitlement", "pii_visible", "in_org_scope", "can_principal_see", cm.RLS_FUNCTION, *cm.MASK_FUNCTIONS]
