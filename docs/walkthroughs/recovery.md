# Recover from an import error or a search interruption

Import `12121212` in the app. Move 7 wins, so move 8 is rejected. The existing board stays in place. Replace the input with `1212121` and load it. Ruby's winning column is shown and further drops are disabled.

For cancellation, import `4`, start analysis, and cancel. The next request starts a fresh worker. Review the same board or replay it natively with a longer wall budget when useful:

```sh
make solve MOVES=4 ARGS='--ms 1'
make solve MOVES=4 ARGS='--ms 30000'
```

Keep `range`, `stop`, and the witness with an interrupted query. Verify the same evidence against the recorded source. [Replay guards](../../web/game.js) · [Cancellation](../../web/app.js) · [Native limits](../../src/main.cpp)
