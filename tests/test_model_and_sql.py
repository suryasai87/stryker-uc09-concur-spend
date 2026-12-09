"""Catalog model, generated SQL hygiene, ER payload and the bundled snapshot."""
import json
import re

from backend import catalog_model as cm
from backend import er_model, medallion
from backend.synth import generate
from fakes import DEPLOYER

FQ = "cat.sch"


def test_every_table_and_column_has_comment_and_pk():
    for t in cm.ALL_TABLES:
        assert t.comment, t.name
        names = [c.name for c in t.columns]
        assert len(names) == len(set(names)), t.name
        assert all(c.comment for c in t.columns), t.name
        assert set(t.primary_key) <= set(names), t.name


def test_row_filtered_tables_have_employee_id():
    for t in cm.row_filtered_tables():
        assert "employee_id" in [c.name for c in t.columns], t.name
    assert len(cm.row_filtered_tables()) == 17


def test_masks_cover_pii_columns():
    pii = re.compile(r"(first_name|last_name|full_name|preferred_name|email|national_id$|date_of_birth|address|postal|phone|iban|bank|card_number|cardholder|attendee_name|npi|employee_name)")
    for t in cm.ALL_TABLES:
        if t.layer == "security":
            continue
        for c in t.columns:
            if pii.search(c.name):
                assert c.mask, f"{t.name}.{c.name} looks like PII but has no mask"
                assert c.mask in cm.MASK_FUNCTIONS


def test_relationships_resolve():
    for frm, to, _label, _kind in cm.RELATIONSHIPS:
        for end in (frm, to):
            t, c = end.split(".")
            assert c in [x.name for x in cm.BY_NAME[t].columns], end


def test_functions_sql_defines_all_masks_and_filter():
    sql = "\n".join(medallion.functions_sql(FQ))
    for name in list(cm.MASK_FUNCTIONS) + ["pii_visible", "in_org_scope", "can_principal_see", cm.RLS_FUNCTION, "principal_has_entitlement"]:
        assert f"FUNCTION {FQ}.{name}(" in sql, name
    assert "current_user()" in sql


def test_governance_attach_sql():
    stmts = [s for t in cm.ALL_TABLES for s in medallion.governance_attach_sql(FQ, t)]
    assert sum("SET ROW FILTER" in s for s in stmts) == 17
    assert sum("SET MASK" in s for s in stmts) == len(cm.masked_columns())


def test_literals_escape_with_backslash_not_doubling():
    assert medallion.lit("Max's Oyster Bar", "STRING") == "'Max\\'s Oyster Bar'"
    assert medallion.lit(None, "STRING") == "NULL"
    assert medallion.lit(True, "BOOLEAN") == "true"
    b = generate(DEPLOYER)
    stmt = medallion.bronze_insert_sql(FQ, cm.BY_NAME["bronze_concur_sae_entry"], b.tables["bronze_concur_sae_entry"])
    assert "''" not in stmt.replace("NULL", "")
    assert stmt.count("\n(") == len(b.tables["bronze_concur_sae_entry"])


def test_entitlement_seed_is_insert_only_and_has_no_literal_email():
    sql = medallion.entitlement_seed_sql(FQ, "abc-sp", DEPLOYER)[0]
    assert "WHEN NOT MATCHED THEN INSERT" in sql and "WHEN MATCHED" not in sql
    assert "@databricks.com" not in open(medallion.__file__).read()


def test_er_payload_domains_cover_each_table_once():
    lb = [{"name": "finding_disposition", "columns": [{"name": "entry_id", "type": "text", "nullable": False, "comment": ""}],
           "comment": "", "primary_key": ["entry_id"], "row_count": 5},
          {"name": "outbox", "columns": [{"name": "id", "type": "bigint", "nullable": False, "comment": ""}], "comment": "",
           "primary_key": ["id"], "row_count": 3}]
    p = er_model.build("cat", "sch", "pgs", {t.name: 5 for t in cm.ALL_TABLES}, lb)
    ids = [t["table"] for s in p["schemas"] for t in s["tables"]] + [f"pgs.{t['name']}" for t in p["lakebase"]["tables"]]
    in_domains = [x for d in p["domains"] for x in d["tables"]]
    assert sorted(ids) == sorted(in_domains)
    known = set(ids)
    for r in p["relationships"]:
        assert r["from_table"] in known and r["to_table"] in known, r
    assert {n["id"] for n in p["architecture"]["nodes"]} >= {"workday", "concur_sae", "concur_dds", "concur_ade", "appzen", "gold", "lakebase"}
    assert all(n["zone"] == "outside" for n in p["architecture"]["nodes"] if n["kind"] == "external")
    masked = [c for s in p["schemas"] for t in s["tables"] for c in t["columns"] if c["masked"]]
    assert len(masked) == len(cm.masked_columns())


def test_snapshot_is_masked(snapshot):
    blob = json.dumps(snapshot)
    clear = [m for m in re.findall(r"[A-Za-z0-9._%+-]{2,}@[A-Za-z0-9.-]+", blob) if "***@" not in m]
    assert clear == []
    for w in snapshot["tables"]["silver_worker"]:
        assert "***" in w["full_name"] and w["home_address"] == "*** REDACTED ***"
    for t in snapshot["tables"].values():
        assert 1 <= len(t) <= 100


def test_functions_replaced_only_when_changed():
    calls = []
    first = medallion.functions_sql(FQ)
    stamped = {medallion.stamp(st)[0]: medallion.stamp(st)[2] for st in first}

    def sql_new(stmt):
        calls.append(stmt)
        return [] if "information_schema.routines" in stmt else []

    assert len(medallion.apply_functions(sql_new, "cat", "sch", FQ)) == len(first)
    existing = [[n, re.search(r"COMMENT '((?:[^'\\]|\\.)*)'", st).group(1)] for n, st in stamped.items()]

    def sql_same(stmt):
        if "information_schema.routines" in stmt:
            return existing
        calls.append(stmt)
        return []

    calls.clear()
    assert medallion.apply_functions(sql_same, "cat", "sch", FQ) == []
    assert calls == []
