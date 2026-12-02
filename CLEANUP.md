# Project cleanup

1. Preserve the submission and an audit copy of the baseline, resource manifest and inventory. Review the recorded paths and compare them with the current workspace. Obtain user approval for the reviewed removal list.
2. End active Codex sessions and stop only verified project processes. Review `.cache`, `.tmp` and any later `.venv`, models or generated data. Resolve each path within this workspace and inspect for junctions or symlinks before removing any reviewed path.
3. Preserve the permanent global Codex CLI and shims under `%APPDATA%\npm`, the GUI, shared Codex sign-in and state, Node.js, npm, Python, Git, Docker and unrelated projects. The accidental Codex package was already uninstalled from `C:\Users\mkesa\.tools`. Preserve the remaining directory metadata and `C:\Users\mkesa\.cache\npm`.
4. Verify the submission backup and preserved tools. Remove the project directory last, only if explicitly authorized. Keep the audit copy available until cleanup is verified.

Normal Codex client logs and session state may persist in the shared profile. The setup ledger records the startup smoke-test session separately.

To undo only the notification setup, remove the `[tui]` notification section added to the project config and start a fresh CLI session. See the resource manifest for the prior state.

## Development resources to review

Review the development section in artifacts/resource_manifest.json and the measured paths in artifacts/workspace_inventory.csv. Preserve the baseline, reports, raw evaluation results, source and any operator data. The project environment is in .venv. The downloaded CPU server, archive, decoder and projector are under .cache/sentineliq-vlm. The public clip and application database are under data. Review data for any operator files added after development.

The run produced local test databases, a Chrome profile, PDF renders and installer scratch under .tmp. Windows ACLs made some generated directories unreadable to the restricted shell. Review any remaining unreadable paths from the authorized owner account before approving removal. Preserve unrelated entries from before development. The local runtime cache and environment can each be removed independently after their processes exit. Recreate the environment from the pinned requirements if needed.

Verify the exact process path and command line before stopping it. Use Ctrl+C in the dedicated Uvicorn or model window. Development cleanup requires no global software removal or Docker operations. Retain the audit records until scope and cleanup have been verified.

## Final audit cleanup scope

The local audit added the attributed reference photo and its one-frame derivative inside data, and separate audit and browser validation databases and profiles inside .tmp. The review archive lives at the project root. Preserve the archive and the protected setup baseline before reviewing exact removal paths. The final audit reused the existing venv, model and runtime. It changed no global packages or network settings.
