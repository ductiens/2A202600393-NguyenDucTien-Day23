# Persistence Evidence

- Checkpointer: `sqlite`
- Database: `checkpoints.db`
- Thread ID: `thread-S01_simple-persist-demo`
- Scenario: `S01_simple`
- History length after first run: `30`
- History length after second run: `36`
- Latest checkpoint id: `1f14ceb1-2626-6b1a-8022-aa16775d0e03`

Result:
- History length increased after rerun on same thread, confirming persisted checkpoints.
- `graph.get_state_history()` and `graph.get_state()` returned checkpointed state snapshots.
