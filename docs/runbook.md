# Failure and recovery

| Symptom | Check and recovery |
|---|---|
| Worker fails to start | Serve the web directory through the loopback HTTP command. Verify `solver.wasm` loads and JavaScript modules are served. Refresh, import the witness, and request analysis again. |
| Search stops within a query | Read `status`, `range`, `candidate_proved`, and `stop`. Replay the same witness with a larger allowed `--ms` or `--cache` on native hardware. Preserve the interrupted JSON. |
| Invalid import | Read the first reported illegal ply. Fix the witness, or restore a known-good export. The current board survives a rejected import. |
| Browser save fails | Export the current match to a JSON file. Import it in a new session after restoring browser storage permissions. |
| Full acceptance times out | Preserve `run.json` and logs. Verify which exact job timed out. Retry that source in a new evidence directory and keep the earlier bundle for diagnosis. |
| Source mismatch | Use the source SHA recorded in `meta.json`, create an isolated checkout at that SHA, and rebuild. The verifier rejects a different checkout. |
| Digest mismatch | Retain the suspect download and compare its URL, byte length, and SHA-256 against the release. Re-fetch the exact asset. |
| Release workflow fails | Inspect the tag's workflow run and raw evidence. Resume staging on a draft after fixing a recoverable job issue. If code changed, use a new preview tag. |
