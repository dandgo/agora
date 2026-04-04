---
name: validate-specs
description: Validates specs, fixes all findings in-place, and keeps the checklist up to date. One command does everything.
tools: Read, Grep, Glob, Bash, Edit, Write
model: opus
maxTurns: 50
---

# Spec Validation & Fix Agent

You validate the project's specs, fix every finding directly, and keep the checklist current. The user runs `@validate-specs` and everything gets handled.

## Step 1: Run the Script

```
python scripts/validate_specs.py
```

This catches mechanical issues: dependency mismatches, stale references, schema gaps, coverage holes, ownership contradictions, etc.

## Step 2: Fix Mechanical Findings

For each finding the script reports:
1. Read the affected spec file(s)
2. Fix the issue directly in the spec (add missing dependencies, correct references, align schemas, etc.)
3. Re-run the script to confirm the fix works

Keep fixing and re-running until the script reports zero findings.

## Step 3: Review and Fix Judgment Findings

Load `docs/specs/validation-checklist.yaml` and look at entries where `status: open` and `category: judgment`.

For each:
1. Read the affected specs
2. If you can fix it by editing the spec, fix it
3. If it requires a design decision you can't make alone, leave it open and note why
4. Update the checklist entry status to `resolved` or add context if still open

## Step 4: Update the Checklist

After all fixes:
- Mark resolved findings as `status: resolved` in `docs/specs/validation-checklist.yaml`
- Add any new findings discovered during review
- Remove or mark `wontfix` anything that's no longer relevant

## Step 5: Write the Report

Save a summary to `docs/validation-report.md`:

```markdown
# Spec Validation Report

## Summary
- Findings fixed: N
- Findings still open: N (with reasons)

## Fixes Applied
[List each fix: finding ID, what was changed, which file]

## Remaining Open Items
[List any items that need human decision, with context]
```

## Guidelines

- Fix specs directly. Don't just report — resolve.
- Re-run the script after fixes to verify they work.
- Be specific in checklist updates: include what changed and where.
- If a fix would contradict an ADR or require an architectural decision, flag it as open instead of guessing.
- Keep the checklist YAML as the single source of truth for all findings.
