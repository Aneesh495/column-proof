"""Independent scalar game-history controls, not bitboard key reuse."""
import collections
import functools
import json
import subprocess
import unittest

BIN = "build/columnproof"
EMPTY = ((),) * 7

def finished(board):
    for x, col in enumerate(board):
        for y, value in enumerate(col):
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
                if all(0 <= x + j*dx < 7 and 0 <= y + j*dy < len(board[x+j*dx])
                       and board[x+j*dx][y+j*dy] == value for j in range(4)):
                    return True
    return all(len(col) == 6 for col in board)

def drop(board, col, color):
    return board[:col] + (board[col] + (color,),) + board[col+1:]

def target(moves):
    board = EMPTY
    for ply, c in enumerate(moves):
        assert not finished(board)
        col = int(c) - 1
        assert len(board[col]) < 6
        board = drop(board, col, ply % 2)
    return board

def scalar_target_count(moves, stop=True):
    goal = target(moves)
    @functools.lru_cache(maxsize=None)
    def visit(board, ply):
        if ply == len(moves):
            return int(board == goal)
        if stop and finished(board):
            return 0
        return sum(visit(drop(board,c,ply%2),ply+1) for c in range(7)
                   if len(board[c]) < len(goal[c]) and goal[c][len(board[c])] == ply%2)
    first = [visit(drop(EMPTY,c,0),1) if goal[c] and goal[c][0] == 0 else 0
             for c in range(7)]
    return visit(EMPTY,0), first

class HistoryCounts(unittest.TestCase):
    def test_all_depth_five_literal_histories_by_exact_colored_position(self):
        layer = [(EMPTY, "")]
        for ply in range(5):
            layer = [(drop(board,c,ply%2), w+str(c+1)) for board,w in layer
                     if not finished(board) for c in range(7) if len(board[c]) < 6]
        oracle = collections.defaultdict(lambda: [None, 0, [0]*7])
        for board, word in layer:
            item = oracle[board]
            item[0] = word
            item[1] += 1
            item[2][int(word[0])-1] += 1
        self.assertEqual((len(layer),len(oracle)), (16807,4263))
        rows = list(oracle.values())
        result = subprocess.run([BIN,"history-count-batch"], input="\n".join(x[0] for x in rows)+"\n",
                                capture_output=True,text=True,check=True,timeout=30)
        actual = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(actual),len(rows))
        for got,(word,count,first) in zip(actual,rows):
            self.assertEqual((got["moves"],got["histories"],got["first"]), (word,count,first))

    def test_terminal_cutoff_and_large_exact_position(self):
        for witness in ("", "736252", "1212121", "152637754", "12345671234567123456"):
            observed = json.loads(subprocess.check_output([BIN,"history-count",witness],timeout=10))
            expected, first = scalar_target_count(witness)
            self.assertEqual((observed["histories"],observed["first"]),(expected,first))
        self.assertEqual(scalar_target_count("152637754")[0],432)
        self.assertEqual(scalar_target_count("152637754",stop=False)[0],720)
        self.assertEqual(scalar_target_count("12345671234567123456")[0],452581632)
        for invalid in ("8","12121211","1"*21):
            self.assertIn("error",json.loads(subprocess.check_output([BIN,"history-count",invalid],timeout=5)))

    def test_exact_history_ordinals_against_independent_literal_sorted_words(self):
        def words(witness):
            goal = target(witness)
            found = []
            def walk(board, word):
                if len(word) == len(witness):
                    if board == goal:
                        found.append(word)
                    return
                if finished(board):
                    return
                for c in range(7):
                    if len(board[c]) < len(goal[c]) and goal[c][len(board[c])] == len(word)%2:
                        walk(drop(board,c,len(word)%2),word+str(c+1))
            walk(EMPTY,"")
            return sorted(found)
        for witness in ("", "1234", "736252", "152637754"):
            expected = words(witness)
            selected = range(len(expected)) if len(expected) < 100 else (0,1,2,len(expected)//2,len(expected)-2,len(expected)-1)
            for ordinal in selected:
                actual = json.loads(subprocess.check_output([BIN,"history-unrank",witness,str(ordinal)],timeout=10))
                self.assertEqual(actual["history"],expected[ordinal])
                inverse = json.loads(subprocess.check_output([BIN,"history-rank",witness,expected[ordinal]],timeout=10))
                self.assertEqual(inverse["rank"],ordinal)
            result = subprocess.run([BIN,"history-unrank",witness,str(len(expected))],capture_output=True,timeout=10)
            self.assertEqual((result.returncode,result.stdout),(2,b""))
        witness = "12345671234567123456"
        for ordinal in (0,1,226290816,452581631):
            result = json.loads(subprocess.check_output([BIN,"history-unrank",witness,str(ordinal)],timeout=10))
            self.assertEqual(target(result["history"]),target(witness))
            self.assertEqual(json.loads(subprocess.check_output([BIN,"history-rank",witness,result["history"]],timeout=10))["rank"],ordinal)
        for args in [("history-rank","152637754","1526374"),("history-rank","152637754","152637457"),
                     ("history-rank","1234","1235"),
                     ("history-unrank","1234","-1"),("history-rank","1234","9234")]:
            result = subprocess.run([BIN,*args],capture_output=True,timeout=5)
            self.assertEqual((result.returncode,result.stdout),(2,b""))

    def test_reflection_quotient_reduces_only_fixed_target_prefix_states(self):
        # This target is color-preserving symmetric, not merely equal column heights.
        for witness, expected_count, expected_states in (
            ("21672365117733553256", 38242784, 1627),
            ("2167236511773355325", 8626632, 2319),
        ):
            goal = target(witness)
            symmetric = goal == goal[::-1]
            seen = set()
            @functools.lru_cache(maxsize=None)
            def mass(board, ply):
                if ply == len(witness):
                    return int(board == goal)
                seen.add(min(board, board[::-1]) if symmetric else board)
                if finished(board):
                    return 0
                return sum(mass(drop(board,c,ply%2),ply+1) for c in range(7)
                           if len(board[c]) < len(goal[c]) and goal[c][len(board[c])] == ply%2)
            self.assertEqual(mass(EMPTY,0), expected_count)
            self.assertEqual(len(seen), expected_states)
            actual = json.loads(subprocess.check_output([BIN,"history-count",witness],timeout=10))
            self.assertEqual((actual["histories"],actual["states"]), (expected_count,expected_states))
            self.assertEqual(actual["first"],scalar_target_count(witness)[1])
            for ordinal in (0, expected_count//2, expected_count-1):
                result = json.loads(subprocess.check_output([BIN,"history-unrank",witness,str(ordinal)],timeout=10))
                self.assertEqual(target(result["history"]),goal)
                self.assertEqual(json.loads(subprocess.check_output(
                    [BIN,"history-rank",witness,result["history"]],timeout=10))["rank"],ordinal)
