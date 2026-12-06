# Release staging

## Context

Assets, notes, and evidence must come from a verified immutable source.

## Decision

Build at the tag, stage a GitHub draft, check hosted digests, then publish a prerelease.

## Consequences

A workflow failure retains staged evidence when possible. A change to the release code requires a new preview tag.

[Implementation](../../.github/workflows/release.yml)
