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


def packed_solver(rules, mirror=False):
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

    def reflect(bits):
        mask=(1 << rules.height)-1
        return sum(((bits >> (stride*x))&mask) << (stride*(rules.width-1-x))
                   for x in range(rules.width))

    @lru_cache(maxsize=350_000)
    def cached(us, them):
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

    def solve(us,them):
        if mirror:
            us,them=min((us,them),(reflect(us),reflect(them)))
        return cached(us,them)

    solve.cache_info=cached.cache_info
    return solve


def family(rules):
    scalar = oracle(rules)
    packed = packed_solver(rules)
    mirrored = packed_solver(rules,mirror=True)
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
        assert score == mirrored(colors[ply % 2],colors[1-ply % 2]), (board,score)
        assert score == packed(*encode(tuple(reversed(board)), rules)[::1 if ply % 2 == 0 else -1])
        if not terminal:
            for _, child, won in candidates(rules, board, ply):
                visit(child, ply + 1, won)

    visit(rules.empty(), 0, False)
    orbit_count=len({min(board,board[::-1]) for board in visited})
    self_mirrored=sum(board==board[::-1] for board in visited)
    assert 2*orbit_count==len(visited)+self_mirrored
    return {'rules':vars(rules),'root':scalar(rules.empty(),0),**counts,
            'mirror_orbits':orbit_count,'self_mirrored':self_mirrored,
            'ordinary_cache_entries':packed.cache_info().currsize,
            'mirror_cache_entries':mirrored.cache_info().currsize}


def main():
    result = [family(Rules(*family_dimensions))
              for family_dimensions in ((3, 3, 3), (4, 3, 3), (4, 3, 4))]
    print(json.dumps(result, separators=(',', ':')))


if __name__ == '__main__':
    main()
