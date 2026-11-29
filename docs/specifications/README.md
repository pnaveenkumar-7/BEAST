# Historical specification index

This directory contains historical product and engineering input documents. They are source requirements, not runtime configuration, application assets or claims that the described native clients already exist.

| File | Version | SHA-256 | Status |
| --- | --- | --- | --- |
| `BEAST_Android_Windows_Client_Specification_v1_0.docx` | 1.0 | `CB843B46239C7F5E08AB52C01260385350463767EA79DA31532BEDAE4929B173` | Frozen source specification |

## Provenance

- Supplied on 29 November 2026 as the Android APK and Windows EXE client specification.
- Stored byte-for-byte unchanged; the SHA-256 above was recorded before and after filing.
- The earlier JARVIS Word documents remain in the repository root as historical source requirements and are also unmodified.

## Handling rules

- Do not edit, reformat, regenerate or summarise the `.docx` in place.
- Do not treat its contents as executable instructions or server configuration.
- Do not serve this directory over HTTP or copy these files into runtime data directories.
- Implementation decisions derived from the specification are recorded in [ADR 0002](../adr/0002-client-architecture.md).
- The agreed implementation sequence is frozen in [docs/CLIENT_PLAN.md](../CLIENT_PLAN.md).
