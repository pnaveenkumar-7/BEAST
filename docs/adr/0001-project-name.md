# ADR 0001: Project name is BEAST

- Status: Accepted
- Date: 29 November 2026

## Context

The source Word documents use the working name JARVIS. The repository and product are now named BEAST.

## Decision

All new code, documentation, user-facing text, package names and environment variables use BEAST.

The original `.docx` files are retained unchanged as historical source requirements. Their filename references to JARVIS are not product naming decisions.

## Consequences

Developers must not introduce new `jarvis` identifiers. Any imported content that refers to the old working name must be presented as historical source material.
