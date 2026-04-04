#!/usr/bin/env python3
"""Deterministic spec validation for the Agora project.

Parses all specs, ADRs, and requirements.md, then runs cross-reference
checks. Exits 0 if all checks pass, 1 if any FAIL.

Usage: python scripts/validate_specs.py
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parent.parent
SPECS_DIR = ROOT / "docs" / "specs"
ADR_DIR = ROOT / "docs" / "architecture" / "decisions"
REQUIREMENTS = ROOT / "docs" / "requirements.md"

# ── Data model ───────────────────────────────────────────────────────────


@dataclass
class Finding:
    check_id: str
    severity: str  # "FAIL" | "WARN"
    message: str
    location: str = ""


def _empty_findings() -> list[Finding]:
    return []


@dataclass
class CheckResult:
    check_id: str
    name: str
    findings: list[Finding] = field(default_factory=_empty_findings)

    @property
    def passed(self) -> bool:
        return not any(f.severity == "FAIL" for f in self.findings)


@dataclass
class Spec:
    id: str
    title: str
    path: Path
    sections: list[str]
    depends_on: list[str]
    requirements: list[str]
    nfrs_applied: list[str]  # NFR-XX and ADR-XXX ids
    body_spec_refs: set[str]
    body_adr_refs: set[str]
    body_text: str
    acceptance_text: str


@dataclass
class ADR:
    id: str
    title: str
    status: str
    path: Path


@dataclass
class Requirements:
    frs: set[str]
    nfrs: set[str]
    table_columns: dict[str, list[str]]  # table name -> column names


# ── Regex patterns ───────────────────────────────────────────────────────

RE_SPEC_H1 = re.compile(r"^# (S\d{2}[a-z]?) \u2014 (.+)$", re.MULTILINE)
RE_ADR_H1 = re.compile(r"^# ADR-(\d{3}): (.+)$", re.MULTILINE)
RE_SECTION_H2 = re.compile(r"^## (.+)$", re.MULTILINE)
RE_DEP_BULLET = re.compile(r"^- \*\*(S\d{2}[a-z]?)\*\*", re.MULTILINE)
RE_REQ_ROW = re.compile(r"^\| ((?:FR|NFR)-\d+) \|", re.MULTILINE)
RE_NFR_BULLET = re.compile(
    r"^- (?:Per )?\*\*((?:NFR|ADR)-\d+)\*\*", re.MULTILINE
)
RE_SPEC_REF = re.compile(r"\bS(\d{2}[a-z]?)\b")
RE_ADR_REF = re.compile(r"\bADR-(\d{3})\b")
RE_SQL_COLUMN = re.compile(r"^\s+(\w+)\s+(?:INTEGER|TEXT|REAL|DATETIME)\b", re.MULTILINE)
RE_SQL_CREATE = re.compile(
    r"CREATE\s+(?:VIRTUAL\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*"
    r"(?:USING\s+\w+\s*)?\((.*?)\);",
    re.DOTALL,
)
RE_EXIT_CODE_ROW = re.compile(r"^\| (\d+) \| (.+?) \|", re.MULTILINE)
RE_ADR_STATUS = re.compile(r"^\*\*Status\*\*:\s*(.+)$", re.MULTILINE)
RE_FENCED_BLOCK = re.compile(r"```.*?```", re.DOTALL)
RE_OWNERSHIP = re.compile(
    r"(?:populated by|owned by|provided by|provides)\s+\*?\*?(S\d{2}[a-z]?)\*?\*?",
    re.IGNORECASE,
)

# ── Parsing layer ────────────────────────────────────────────────────────


def _split_sections(text: str) -> dict[str, str]:
    """Split markdown into {section_name: section_body} by ## headers."""
    parts: dict[str, str] = {}
    current = "_preamble"
    lines: list[str] = []
    for line in text.splitlines():
        m = RE_SECTION_H2.match(line)
        if m:
            parts[current] = "\n".join(lines)
            current = m.group(1)
            lines = []
        else:
            lines.append(line)
    parts[current] = "\n".join(lines)
    return parts


def _strip_fenced(text: str) -> str:
    """Remove fenced code blocks to avoid false positives in ref scanning."""
    return RE_FENCED_BLOCK.sub("", text)


def parse_spec(path: Path) -> Spec | None:
    text = path.read_text()
    m = RE_SPEC_H1.search(text)
    if not m:
        return None
    spec_id = m.group(1)
    title = m.group(2)

    sections_dict = _split_sections(text)
    section_names = [
        s for s in sections_dict if s != "_preamble"
    ]

    # Depends On
    dep_section = sections_dict.get("Depends On", "")
    depends_on = RE_DEP_BULLET.findall(dep_section)

    # Requirements Covered
    req_section = sections_dict.get("Requirements Covered", "")
    requirements = RE_REQ_ROW.findall(req_section)

    # NFRs Applied
    nfr_section = sections_dict.get("NFRs Applied", "")
    nfrs_applied = RE_NFR_BULLET.findall(nfr_section)

    # Body refs (strip code blocks to reduce false positives)
    stripped = _strip_fenced(text)
    body_spec_refs = {f"S{m}" for m in RE_SPEC_REF.findall(stripped)} - {spec_id}
    body_adr_refs = {f"ADR-{n}" for n in RE_ADR_REF.findall(stripped)}

    acceptance_text = sections_dict.get("Acceptance Criteria", "")

    return Spec(
        id=spec_id,
        title=title,
        path=path,
        sections=section_names,
        depends_on=depends_on,
        requirements=requirements,
        nfrs_applied=nfrs_applied,
        body_spec_refs=body_spec_refs,
        body_adr_refs=body_adr_refs,
        body_text=text,
        acceptance_text=acceptance_text,
    )


def parse_adr(path: Path) -> ADR | None:
    text = path.read_text()
    m = RE_ADR_H1.search(text)
    if not m:
        return None
    status_m = RE_ADR_STATUS.search(text)
    return ADR(
        id=f"ADR-{m.group(1)}",
        title=m.group(2),
        status=status_m.group(1).strip() if status_m else "Unknown",
        path=path,
    )


def parse_requirements(path: Path) -> Requirements:
    text = path.read_text()
    lines = text.splitlines()

    frs = set(re.findall(r"^\| (FR-\d+) \|", text, re.MULTILINE))
    nfrs = set(re.findall(r"^\| (NFR-\d+) \|", text, re.MULTILINE))

    # Parse schema tables: find **`table_name`** headers and collect
    # column rows from the immediately following markdown table.
    table_columns: dict[str, list[str]] = {}
    table_header_re = re.compile(r"^\*\*`(\w+)`\*\* \u2014")

    i = 0
    while i < len(lines):
        m = table_header_re.match(lines[i])
        if m:
            table_name = m.group(1)
            cols: list[str] = []
            # Scan forward for column rows (| `col_name` | ... |)
            j = i + 1
            while j < len(lines):
                line = lines[j]
                cm = re.match(r"^\| `(\w+)` \|", line)
                if cm:
                    cols.append(cm.group(1))
                    j += 1
                elif line.startswith("| Column") or line.startswith("|---"):
                    j += 1  # skip header/separator rows
                elif line.strip() == "":
                    j += 1  # skip blank lines between header and table
                else:
                    break  # end of this table
            if cols:
                table_columns[table_name] = cols
            i = j
        else:
            i += 1

    return Requirements(frs=frs, nfrs=nfrs, table_columns=table_columns)


def parse_s02_schema(path: Path) -> dict[str, list[str]]:
    """Extract table -> columns from S02's SQL DDL blocks."""
    text = path.read_text()
    tables: dict[str, list[str]] = {}

    # Find fenced SQL blocks
    in_sql = False
    sql_buf: list[str] = []
    for line in text.splitlines():
        if line.strip().startswith("```sql"):
            in_sql = True
            sql_buf = []
        elif line.strip() == "```" and in_sql:
            in_sql = False
            sql_text = "\n".join(sql_buf)
            for m in RE_SQL_CREATE.finditer(sql_text):
                table_name = m.group(1)
                body = m.group(2)
                cols: list[str] = []
                for col_line in body.splitlines():
                    cm = RE_SQL_COLUMN.match(col_line)
                    if cm:
                        cols.append(cm.group(1))
                if cols:
                    tables[table_name] = cols
        elif in_sql:
            sql_buf.append(line)

    return tables


# ── Check functions ──────────────────────────────────────────────────────

REQUIRED_SECTIONS = [
    "Summary",
    "Requirements Covered",
    "Depends On",
    "Design References",
    "Acceptance Criteria",
    "NFRs Applied",
]


def check_spec_structure(specs: dict[str, Spec]) -> CheckResult:
    """STRUCT-001: Every spec has required sections in correct order."""
    result = CheckResult("STRUCT-001", "Spec section structure")
    for sid, spec in sorted(specs.items()):
        present = spec.sections
        for req in REQUIRED_SECTIONS:
            if req not in present:
                result.findings.append(Finding(
                    "STRUCT-001", "FAIL",
                    f"{sid}: missing required section '## {req}'",
                    f"{spec.path.name}",
                ))
        # Check order of required sections that are present
        filtered = [s for s in present if s in REQUIRED_SECTIONS]
        expected_order = [s for s in REQUIRED_SECTIONS if s in filtered]
        if filtered != expected_order:
            result.findings.append(Finding(
                "STRUCT-001", "WARN",
                f"{sid}: required sections out of order: {filtered}",
                f"{spec.path.name}",
            ))
    return result


def check_dependency_accuracy(specs: dict[str, Spec]) -> CheckResult:
    """DEP-001: Declared dep has a variant mismatch in body.

    Only flags when the body references a *variant* of a declared dep
    (e.g., declares S06 but body only references S06a). Does NOT flag
    deps that simply aren't mentioned by ID — specs often reference
    deps by function name rather than spec ID.
    """
    result = CheckResult("DEP-001", "Dependency accuracy")

    for sid, spec in sorted(specs.items()):
        for dep in spec.depends_on:
            # Check if body references a variant (e.g., dep=S06, body has S06a)
            base = re.match(r"S(\d{2})", dep)
            if not base:
                continue
            base_num = base.group(1)
            # Find all body refs with the same base number but different suffix
            variants_in_body = {
                r for r in spec.body_spec_refs
                if r.startswith(f"S{base_num}") and r != dep and r != sid
            }
            if variants_in_body and dep not in spec.body_spec_refs:
                result.findings.append(Finding(
                    "DEP-001", "FAIL",
                    f"{sid}: declares dependency on {dep} but body only references "
                    f"{', '.join(sorted(variants_in_body))} — dependency may be wrong",
                    f"{spec.path.name} (Depends On)",
                ))
    return result


def check_undeclared_deps(specs: dict[str, Spec]) -> CheckResult:
    """DEP-002: Body references spec with possessive/provider pattern but not in Depends On."""
    result = CheckResult("DEP-002", "Undeclared dependencies")
    provider_re = re.compile(
        r"(?:S(\d{2}[a-z]?))'s|"
        r"from S(\d{2}[a-z]?)\b|"
        r"via S(\d{2}[a-z]?)\b|"
        r"S(\d{2}[a-z]?) provides"
    )

    for sid, spec in sorted(specs.items()):
        stripped = _strip_fenced(spec.body_text)
        matches = provider_re.findall(stripped)
        for groups in matches:
            ref = next((g for g in groups if g), None)
            if not ref:
                continue
            ref_id = f"S{ref}"
            if ref_id == sid:
                continue
            if ref_id not in spec.depends_on and ref_id in specs:
                result.findings.append(Finding(
                    "DEP-002", "WARN",
                    f"{sid}: references {ref_id} as provider/source but not in Depends On",
                    f"{spec.path.name}",
                ))
    # Deduplicate
    seen: set[str] = set()
    deduped: list[Finding] = []
    for f in result.findings:
        if f.message not in seen:
            seen.add(f.message)
            deduped.append(f)
    result.findings = deduped
    return result


def check_stale_refs(specs: dict[str, Spec]) -> CheckResult:
    """REF-001: Known stale cross-reference patterns."""
    result = CheckResult("REF-001", "Stale cross-references")

    patterns = [
        (
            re.compile(r"S07'?s?\s+`?atomic_write", re.IGNORECASE),
            "references 'S07's atomic_write' — should be agora.util (S01)",
        ),
        (
            re.compile(r"S07 provides `?atomic_write", re.IGNORECASE),
            "claims 'S07 provides atomic_write' — moved to agora.util (S01)",
        ),
    ]

    for sid, spec in sorted(specs.items()):
        for pattern, msg in patterns:
            if pattern.search(spec.body_text):
                result.findings.append(Finding(
                    "REF-001", "FAIL",
                    f"{sid}: {msg}",
                    f"{spec.path.name}",
                ))
    return result


def check_adr_citations(
    specs: dict[str, Spec], adrs: dict[str, ADR]
) -> CheckResult:
    """ADR-001: ADRs referenced in body should appear in NFRs Applied."""
    result = CheckResult("ADR-001", "ADR citation coverage")

    for sid, spec in sorted(specs.items()):
        nfr_adrs = {n for n in spec.nfrs_applied if n.startswith("ADR-")}
        for adr_id in sorted(spec.body_adr_refs):
            if adr_id not in nfr_adrs and adr_id in adrs:
                result.findings.append(Finding(
                    "ADR-001", "WARN",
                    f"{sid}: references {adr_id} in body but not in NFRs Applied",
                    f"{spec.path.name}",
                ))
    return result


def check_fr_nfr_coverage(
    specs: dict[str, Spec], reqs: Requirements
) -> CheckResult:
    """COV-001: Every FR/NFR has at least one covering spec."""
    result = CheckResult("COV-001", "FR/NFR coverage")

    covered_ids: set[str] = set()
    for spec in specs.values():
        covered_ids.update(spec.requirements)

    for fr in sorted(reqs.frs):
        if fr not in covered_ids:
            result.findings.append(Finding(
                "COV-001", "FAIL",
                f"{fr}: not covered by any spec's Requirements Covered table",
                "requirements.md",
            ))

    for nfr in sorted(reqs.nfrs):
        if nfr not in covered_ids:
            # NFRs are often cross-cutting, applied via NFRs Applied section
            # Check if any spec lists it there
            applied = any(
                nfr in spec.nfrs_applied for spec in specs.values()
            )
            if not applied:
                result.findings.append(Finding(
                    "COV-001", "WARN",
                    f"{nfr}: not in any spec's Requirements Covered or NFRs Applied",
                    "requirements.md",
                ))

    return result


def check_schema_consistency(
    reqs: Requirements, s02_schema: dict[str, list[str]]
) -> CheckResult:
    """SCHEMA-001: Column lists match between requirements.md and S02 DDL."""
    result = CheckResult("SCHEMA-001", "Schema consistency")

    for table_name in ["files", "metrics", "budgets"]:
        req_cols = set(reqs.table_columns.get(table_name, []))
        s02_cols = set(s02_schema.get(table_name, []))

        if not req_cols and not s02_cols:
            continue

        in_s02_only = s02_cols - req_cols
        in_req_only = req_cols - s02_cols

        for col in sorted(in_s02_only):
            result.findings.append(Finding(
                "SCHEMA-001", "FAIL",
                f"{table_name} table: S02 has column '{col}' not in requirements.md",
                f"S02-sqlite-state.md vs requirements.md",
            ))

        for col in sorted(in_req_only):
            result.findings.append(Finding(
                "SCHEMA-001", "FAIL",
                f"{table_name} table: requirements.md has column '{col}' not in S02",
                f"requirements.md vs S02-sqlite-state.md",
            ))

    return result


def check_exit_codes(specs: dict[str, Spec]) -> CheckResult:
    """EXIT-001: Exit codes defined in S01 vs referenced in other specs."""
    result = CheckResult("EXIT-001", "Exit code consistency")

    s01 = specs.get("S01")
    if not s01:
        result.findings.append(Finding(
            "EXIT-001", "FAIL", "S01 spec not found", ""
        ))
        return result

    # Extract defined codes from S01
    defined_codes: dict[str, str] = {}
    for m in RE_EXIT_CODE_ROW.finditer(s01.body_text):
        defined_codes[m.group(1)] = m.group(2).strip()

    # Scan other specs for "exit code N" or "exit N" or "exits with code N"
    exit_ref_re = re.compile(r"exit(?:s? with)?\s+(?:code\s+)?(\d+)", re.IGNORECASE)
    for sid, spec in sorted(specs.items()):
        if sid == "S01":
            continue
        for m in exit_ref_re.finditer(_strip_fenced(spec.body_text)):
            code = m.group(1)
            if code not in defined_codes:
                result.findings.append(Finding(
                    "EXIT-001", "FAIL",
                    f"{sid}: references exit code {code} not defined in S01",
                    f"{spec.path.name}",
                ))

    return result


def check_ownership(specs: dict[str, Spec]) -> CheckResult:
    """OWN-001: Ownership claims for shared artifacts are consistent."""
    result = CheckResult("OWN-001", "Ownership consistency")

    # Track who claims to own/populate what
    claims: dict[str, list[tuple[str, str]]] = defaultdict(list)
    # artifact -> [(claiming_spec, claim_text)]

    ownership_re = re.compile(
        r"((?:populated|provided|owned) by)\s+\*?\*?(S\d{2}[a-z]?)\*?\*?",
        re.IGNORECASE,
    )

    for sid, spec in sorted(specs.items()):
        stripped = _strip_fenced(spec.body_text)
        for m in ownership_re.finditer(stripped):
            verb = m.group(1).lower()
            owner = m.group(2)
            # Get surrounding context for the artifact name
            start = max(0, m.start() - 80)
            context = stripped[start:m.end() + 20].replace("\n", " ").strip()
            claims[context].append((sid, f"{verb} {owner}"))

    # Look for the specific known contradiction: file_articles population
    file_articles_claims: list[tuple[str, str]] = []
    for sid, spec in sorted(specs.items()):
        text = _strip_fenced(spec.body_text).lower()
        # Look for file_articles + populated/populates pattern
        for m in re.finditer(
            r"file_articles.*?(?:populated|populates)\s+(?:by\s+)?(S\d{2}[a-z]?)|"
            r"(S\d{2}[a-z]?).*?(?:populates?|populate)\s+.*?file_articles",
            text, re.IGNORECASE
        ):
            owner = m.group(1) or m.group(2)
            if owner:
                file_articles_claims.append((sid, owner.upper()))

    if file_articles_claims:
        owners = {claim[1] for claim in file_articles_claims}
        if len(owners) > 1:
            details = ", ".join(
                f"{sid} says {owner}" for sid, owner in file_articles_claims
            )
            result.findings.append(Finding(
                "OWN-001", "FAIL",
                f"file_articles table: conflicting ownership — {details}",
                "S02/S07/S08",
            ))

    return result


def check_xref_existence(
    specs: dict[str, Spec], adrs: dict[str, ADR]
) -> CheckResult:
    """XREF-001: All referenced specs and ADRs exist as files."""
    result = CheckResult("XREF-001", "Cross-reference existence")
    all_spec_ids = set(specs.keys())
    all_adr_ids = set(adrs.keys())

    for sid, spec in sorted(specs.items()):
        for ref_id in sorted(spec.body_spec_refs):
            if ref_id not in all_spec_ids:
                result.findings.append(Finding(
                    "XREF-001", "FAIL",
                    f"{sid}: references {ref_id} but no spec file found",
                    f"{spec.path.name}",
                ))

        for adr_ref in sorted(spec.body_adr_refs):
            if adr_ref not in all_adr_ids:
                result.findings.append(Finding(
                    "XREF-001", "FAIL",
                    f"{sid}: references {adr_ref} but no ADR file found",
                    f"{spec.path.name}",
                ))

    return result


# ── Runner ───────────────────────────────────────────────────────────────


def load_all() -> (
    tuple[dict[str, Spec], dict[str, ADR], Requirements, dict[str, list[str]]]
):
    specs: dict[str, Spec] = {}
    for p in sorted(SPECS_DIR.glob("S*.md")):
        spec = parse_spec(p)
        if spec:
            specs[spec.id] = spec

    adrs: dict[str, ADR] = {}
    for p in sorted(ADR_DIR.glob("*.md")):
        if p.name == "CLAUDE.md":
            continue
        adr = parse_adr(p)
        if adr:
            adrs[adr.id] = adr

    reqs = parse_requirements(REQUIREMENTS)

    s02_path = SPECS_DIR / "S02-sqlite-state.md"
    s02_schema = parse_s02_schema(s02_path) if s02_path.exists() else {}

    return specs, adrs, reqs, s02_schema


def main() -> int:
    specs, adrs, reqs, s02_schema = load_all()

    print(f"Loaded {len(specs)} specs, {len(adrs)} ADRs, "
          f"{len(reqs.frs)} FRs, {len(reqs.nfrs)} NFRs\n")

    checks = [
        check_spec_structure(specs),
        check_dependency_accuracy(specs),
        check_undeclared_deps(specs),
        check_stale_refs(specs),
        check_adr_citations(specs, adrs),
        check_fr_nfr_coverage(specs, reqs),
        check_schema_consistency(reqs, s02_schema),
        check_exit_codes(specs),
        check_ownership(specs),
        check_xref_existence(specs, adrs),
    ]

    total_fail = 0
    total_warn = 0

    for result in checks:
        fails = sum(1 for f in result.findings if f.severity == "FAIL")
        warns = sum(1 for f in result.findings if f.severity == "WARN")
        total_fail += fails
        total_warn += warns

        if result.passed and not result.findings:
            print(f"[PASS] {result.check_id}: {result.name}")
        elif result.passed:
            print(f"[WARN] {result.check_id}: {result.name} ({warns} warning(s))")
        else:
            print(f"[FAIL] {result.check_id}: {result.name} ({fails} failure(s))")

        for f in result.findings:
            print(f"  {f.severity}: {f.message}")
            if f.location:
                print(f"    at {f.location}")

    print(f"\n{len(checks)} checks | {total_fail} failure(s) | {total_warn} warning(s)")

    return 1 if total_fail > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
