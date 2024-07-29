# Rules and score contract

Ruby plays first. A drop occupies the lowest open cell in a selected column. Four or more consecutive stones of one color in a row, column, or diagonal end the game. A full board ends in a draw if the final drop did not connect four. A full column takes no further drops. No moves follow a win or draw. Play has no chess clock.

The native engine, proof checker, and browser require a reachability witness from an empty board. They reject invalid columns, impossible drops, and continued play after a terminal state. Parity and gravity are necessary constraints on board diagrams. A syntactically consistent diagram can still lack a legal move ordering. The shipped importer accepts witnessed moves and witnessed replay trees.

## WDL, distance, and turns

At absolute terminal ply `t`, a decisive win is worth `43 − t` to the winner and its negation to the loser. At query ply `p`, distance is `43 − |score| − p`. Draw is score zero with null distance. The returned perspective belongs to the side to move. On a terminal board the prospective next side has already lost if the last drop won. Its distance is zero.

Maximization favors a faster win, a draw above a loss, and a delayed loss. Scores negate across edges because the time index is absolute. Ruby wins on odd plies and therefore has even positive scores. Amber wins on even plies and has odd positive scores. With an interval for one side, negate and swap its endpoints to change perspective.

An exact value alone can coexist with unfinished move analysis. `candidate_proved` reports a proved optimal recommendation. `optimal` lists the moves whose optimality has been proved. The set is complete when `alternatives_complete` is true. `stop` records a node limit, time limit, or signal. An approximate bot profile can pick moves using a heuristic. Null WDL corresponds to bounds that straddle more than one possible WDL class. The score bounds are logical constraints and carry no probability.

## Search arguments

There are 69 minimal connect-four segments. The breakdown is 24 horizontal, 21 vertical, and 24 diagonals. A sentinel row between columns prevents wraparound. The side-to-move mask and occupied mask combine into a collision-free 49-bit identity. In each lane of height `h`, the occupied mask is `2^h − 1` and the color bits are smaller than `2^h`. Their sum gives disjoint code ranges for distinct heights. Table slots can collide. Full identities are compared before a bound is reused.

An immediate winning drop dominates every other continuation. When it is absent, a move that allows the opponent to win immediately loses in two plies. If any move survives that turn, the losing drop cannot improve the score. A unique playable opponent threat forces a reply among surviving moves. Multiple distinct playable opponent threats cannot both be filled in one drop. Dropping directly below a supported opponent threat opens it on the next turn. If every move loses immediately, the two-ply loss is exact. If a move survives, the first possible loss from that move is at least four plies away and the first possible win is at least three plies away. Near a full board, these ceilings and floors include zero when the corresponding side has exhausted its possible winning turns.

Mirror images have equal value by horizontal reflection of every legal move and terminal segment. A mirror-fixed state needs one child from each mirrored pair during search. Enumerating move scores restores both physical columns. The number of playable threats only orders moves. The engine uses terminal-ply parity to skip unattainable scores after establishing WDL.

Every recursive edge consumes a square. The unbudgeted recursion terminates and is exact for a reachable state by induction on the remaining square count. A coarse tree bound is the sum of `7^d` for `0 <= d <= 42 - p` before reuse. This establishes coverage for the algorithm. The bound gives no practical runtime guarantee for every standard position. The hardware campaign measures finite samples.
