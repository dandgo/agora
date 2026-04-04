# S21 — Output Formats

## Summary

Implement alternative output formats for Q&A and wiki content: Marp slide decks and matplotlib charts. These extend the agent's ability to present knowledge beyond plain markdown.

## Requirements Covered

| ID | Requirement | Priority |
|----|------------|----------|
| FR-31 | Output formats: Marp slides, matplotlib charts | Could |

## Depends On

- **S12** — Q&A system (output formats apply to Q&A answers)
- **S06** — agent generates the structured content for slides/charts

## Design References

- **Q&A System**: `docs/requirements.md` — Q&A section (output formats: markdown, Marp slides, matplotlib charts)

## Acceptance Criteria

- [ ] `agora ask --format slides "<question>"` generates a Marp-compatible markdown slide deck
- [ ] `agora ask --format chart "<question>"` generates a matplotlib chart (saved as image)
- [ ] Default format remains markdown
- [ ] Marp output uses valid Marp syntax (front matter, `---` slide separators)
- [ ] Chart output: agent specifies data + chart type, code generates the image
- [ ] Output files saved to a configurable location or printed to stdout (slides as markdown)
- [ ] Tests: integration tests with mock LLM for slide/chart generation

## NFRs Applied

None beyond general testing (FR-18).
