"""Scalar game rules and memoized minimax, independent of production bitboards."""

from dataclasses import dataclass
from functools import lru_cache

DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))


@dataclass(frozen=True)
class Rules:
    width: int = 7
    height: int = 6
    target: int = 4

    @property
    def capacity(self):
        return self.width * self.height

    def empty(self):
        return ((),) * self.width

    def legal(self, board):
        return tuple(index for index, col in enumerate(board) if len(col) < self.height)

    def win(self, board, index, row, player):
        for dx, dy in DIRECTIONS:
            length = 1
            for sign in (1, -1):
                x = index + dx * sign
                y = row + dy * sign
                while 0 <= x < self.width and 0 <= y < len(board[x]) and board[x][y] == player:
                    length += 1
                    x += dx * sign
                    y += dy * sign
            if length >= self.target:
                return True
        return False

    def drop(self, board, index, player):
        if not 0 <= index < self.width or len(board[index]) >= self.height:
            raise ValueError('unplayable column')
        child = board[:index] + (board[index] + (player,),) + board[index + 1:]
        return child, self.win(child, index, len(board[index]), player)

    def replay(self, moves):
        if type(moves) is not str or len(moves) > self.capacity:
            raise ValueError('bad witness')
        board = self.empty()
        won = False
        for ply, column in enumerate(moves):
            if won:
                raise ValueError('post-terminal witness')
            if not '1' <= column <= str(self.width):
                raise ValueError('bad witness column')
            board, won = self.drop(board, int(column) - 1, ply % 2 + 1)
        return board, won


def candidates(rules, board, ply):
    player = ply % 2 + 1
    return [(index, *rules.drop(board, index, player)) for index in rules.legal(board)]


def oracle(rules):
    @lru_cache(maxsize=350_000)
    def value(board, ply):
        moves = candidates(rules, board, ply)
        if not moves:
            return 0
        if any(won for _, _, won in moves):
            return rules.capacity - ply
        return max(-value(child, ply + 1) for _, child, _ in moves)
    return value


def quick(rules, board, moves):
    """Scalar certified one- and two-ply cases for stratified sampling."""
    ply = len(moves)
    choices = candidates(rules, board, ply)
    if not choices:
        return 0
    if any(won for _, _, won in choices):
        return rules.capacity - ply
    for _, child, _ in choices:
        if not any(won for _, _, won in candidates(rules, child, ply + 1)):
            return None
    return -(rules.capacity - ply - 1)


def label(score):
    return 'win' if score > 0 else 'loss' if score < 0 else 'draw'


def distance(rules, score, ply):
    return rules.capacity + 1 - abs(score) - ply if score else None
