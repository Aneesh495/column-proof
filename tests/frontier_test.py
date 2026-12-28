"""Bounded history multiplicity checked against independent scalar boards."""
import collections
import json
import subprocess
import unittest

def oracle(history, depth, representatives=False):
    board=[[] for _ in range(7)]
    for i,c in enumerate(history):board[int(c)-1].append(i%2+1)
    def finish(b):
        for x in range(7):
            for y,s in enumerate(b[x]):
                for dx,dy in ((1,0),(0,1),(1,1),(1,-1)):
                    if all(0<=x+j*dx<7 and 0<=y+j*dy<len(b[x+j*dx]) and b[x+j*dx][y+j*dy]==s for j in range(4)):return True
        return all(len(c)==6 for c in b)
    layer=[tuple(map(tuple,board))]
    out=[]
    root_fixed = layer[0] == layer[0][::-1]
    peak = 0
    for ply in range(depth+1):
        counts=collections.Counter(layer)
        keys = {min(b,b[::-1]) for b in counts} if root_fixed else counts
        peak = max(peak, len(keys))
        out.append({"depth":ply,"histories":len(layer),"positions":len(counts),
                    "terminal_histories":sum(n for b,n in counts.items() if finish(b)),
                    "terminal_positions":sum(finish(b) for b in counts),
                    "max_multiplicity":max(counts.values(),default=0)})
        layer=[b[:i]+(b[i]+((len(history)+ply)%2+1,),)+b[i+1:]
               for b in layer if not finish(b) for i in range(7) if len(b[i])<6]
    return (out, root_fixed, peak) if representatives else out

class FrontierTests(unittest.TestCase):
    def run_frontier(self,history,depth):
        return json.loads(subprocess.check_output(["build/columnproof","frontier",str(depth),history],timeout=10))["layers"]
    def test_exact_weighted_frontier(self):
        for history,depth in [("",4),("121212",3),("1212121",3),("111111",2),("736252",3)]:
            with self.subTest(history=history):self.assertEqual(self.run_frontier(history,depth),oracle(history,depth))
        self.assertEqual(self.run_frontier("",6)[-1],{"depth":6,"histories":117649,"positions":16422,
                         "terminal_histories":0,"terminal_positions":0,"max_multiplicity":36})
    def test_reflection_quotient_preserves_labeled_frontier_mass(self):
        for history,depth in [("",6),("1177",5),("11771375",5),("117",5),("1212121",3)]:
            expected, symmetric, peak = oracle(history,depth,representatives=True)
            observed = json.loads(subprocess.check_output(
                ["build/columnproof","frontier",str(depth),history],timeout=10))
            self.assertEqual(observed["layers"],expected)
            self.assertEqual(observed["mirror_quotient"],symmetric)
            self.assertEqual(observed["peak_representatives"],peak)
        self.assertEqual(oracle("",6,representatives=True)[2],8231)
    def test_invalid_and_bound(self):
        for args in [("7",""),("2","8"),("2","12121211"),("2","","extra")]:
            result=subprocess.run(["build/columnproof","frontier",*args],capture_output=True,timeout=5)
            self.assertEqual(result.returncode,2)
            self.assertEqual(result.stdout,b"")
