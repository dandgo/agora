# ADR-014: Web Search Deferred to V2

**Status**: Accepted
**Date**: 2026-04-03
**Findings**: M-38

## Context

NFR-15 ("Agent can use web search to fill knowledge gaps") is a "Should" priority requirement but no spec covers it in v1. It would require adding a web search tool to the agent's tool registry, handling rate limits, and dealing with potentially unreliable external content.

## Decision

Explicitly defer NFR-15 to v2. The requirement is marked as "Should (deferred to v2)" in requirements.md.

The agent's tool registry (S06) is designed with a fixed set of 7 tools. Adding web search would be tool #8 — architecturally straightforward but not worth the v1 scope increase.

## Consequences

- V1 agent operates purely on local content (raw files + wiki state)
- No dependency on external search APIs in v1
- Web search can be added as a new tool in the agent registry without architectural changes
- Knowledge gaps that require external information must be filled by adding raw files manually
