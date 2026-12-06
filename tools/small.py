"""Exhaustively compare independent representations on three finite families."""
import json
from functools import lru_cache

from oracle import Rules, candidates, oracle


def encode(board, rules):
    masks = [0, 0]
    for x, col in enumerate(board):
        for y, player in enumerate(col):
            masks[player - 1] |= 1 << (x * (rules.height + 1) + y)
    return masks


def packed_solver(rules):
    stride = rules.height + 1
    feet = sum(1 << (stride * x) for x in range(rules.width))
    field = feet * ((1 << rules.height) - 1)
    steps = (1, stride - 1, stride, stride + 1)

    def won(stones):
        for step in steps:
            run = stones
            for offset in range(1, rules.target):
                run &= stones >> (offset * step)
            if run:
                return True
        return False

    @lru_cache(maxsize=350_000)
    def solve(us, them):
        occupied = us | them
        ply = occupied.bit_count()
        if won(them):
            return ply - (rules.capacity + 1)
        drops = (occupied + feet) & field
        if not drops:
            return 0
        answer = -rules.capacity
        while drops:
            bit = drops & -drops
            drops ^= bit
            answer = max(answer, -solve(them, us | bit))
        return answer

    return solve


def family(rules):
    scalar = oracle(rules)
    packed = packed_solver(rules)
    visited = set()
    counts = {'states': 0, 'terminal': 0, 'win': 0, 'draw': 0, 'loss': 0}

    def visit(board, ply, terminal):
        if board in visited:
            return
        visited.add(board)
        counts['states'] += 1
        counts['terminal'] += int(terminal or ply == rules.capacity)
        score = ply - (rules.capacity + 1) if terminal else scalar(board, ply)
        counts['win' if score > 0 else 'loss' if score < 0 else 'draw'] += 1
        colors = encode(board, rules)
        assert score == packed(colors[ply % 2], colors[1 - ply % 2]), (board, score)
        assert score == packed(*encode(tuple(reversed(board)), rules)[::1 if ply % 2 == 0 else -1])
        if not terminal:
            for _, child, won in candidates(rules, board, ply):
                visit(child, ply + 1, won)

    visit(rules.empty(), 0, False)
    return {'rules': vars(rules), 'root': scalar(rules.empty(), 0), **counts}


def main():
    result = [family(Rules(*family_dimensions))
              for family_dimensions in ((3, 3, 3), (4, 3, 3), (4, 3, 4))]
    print(json.dumps(result, separators=(',', ':')))


if __name__ == '__main__':
    main()
