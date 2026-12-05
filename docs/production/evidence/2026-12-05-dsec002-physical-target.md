# DSEC-002 — explicit physical target probes removed (candidate)

Base: `f2e7c47636128cb00d0fd1a9312feffe76c34a51`. This is a bounded implementation slice, not DSEC-002 acceptance.

- Windows: entered URL is no longer passed to the OS DNS/DoH/TCP/TLS/HTTP layered probe; Direct is excluded from the target's native probe list. No unloaded live profile is measured. All unmeasured Direct layers are skipped; they cannot teach network restriction memory or claim site outage.
- Android: physical diagnostics take no URL/hostname and report local link state; removed the former explicit physical-network DNS/DoH/TCP/TLS/HTTP target path. Existing native named-profile HTTPS checks and cancellation remain.
- Both platforms retain existing comparison of personal profiles; precise selected-policy inheritance, native resolver path (particularly checker/endpoint DNS), redirects/HEAD/GET, captured physical observer and protected observer remain open. No guarantee about native DNS, application traffic or physical-device privacy is inferred from this change.
- Tests added: Windows candidate admission (including zero loaded profiles), absent-layer classifier; Android JVM local link observation is not target evidence. CI and native packet-capture receipt NOT_RUN at authoring. Full Windows and Android CI required before merge. No release produced or signed.

Next: validate current head, capture a synthetic target through the native profile checker and both observers, and enforce exact selected path or explicit unavailability; update shared registry only with coordinator after DSEC-001 PR #70 integration.
