import assert from 'node:assert/strict';
import { test } from 'node:test';
import { queryReport } from '../web/query-report.js';
import { append, children, inspect, match, scoreText, session, textImport } from '../web/game.js';

test('a witness stops at a win, including with empty columns', () => {
  const final = inspect('1212121');
  assert.equal(final.winner, 1);
  assert.equal(final.toMove, 0);
  assert.equal(final.line.length, 4);
  assert.throws(() => inspect('12121217'), /follows a win/);
});

test('alternating six stones fill a column without a winner', () => {
  assert.equal(inspect('111111').winner, 0);
  assert.throws(() => inspect('1111111'), /Column 1 is full/);
  assert.throws(() => inspect('8'), /column digits/);
});

test('replay fork retains both futures and checks every imported branch', () => {
  const game = match();
  append(game, 4);
  append(game, 6);
  game.cursor = '4';
  append(game, 7);
  assert.deepEqual(children(game, '4'), ['46', '47']);
  assert.deepEqual(session(JSON.parse(JSON.stringify(game))), game);
  assert.throws(() => session({ ...game, nodes: ['', '46'] }));
  assert.throws(() => session({ ...game, nodes: [...game.nodes, '12121218'] }));
  assert.deepEqual(textImport('4, 6 7', 2, 'solver').nodes, ['', '4', '46', '467']);
});

test('terminal and mate distances use absolute winning ply', () => {
  assert.equal(scoreText(36, 6), 'Win in 1 ply');
  assert.equal(scoreText(-36, 7), 'Loss');
  assert.equal(scoreText(0, 42), 'Draw');
});

test('append accepts exactly one integer column and leaves invalid replay unchanged', () => {
  const game = match();
  for (const column of ['', '12', 12, [1, 2], '4', NaN, 0, 8, 1.5]) {
    assert.throws(() => append(game, column), /single column/);
    assert.deepEqual(game, match());
  }
  append(game, 4);
  assert.equal(game.cursor, '4');
  assert.deepEqual(game.nodes, ['', '4']);
  assert.deepEqual(session(game), game);
});

test('query report presentation refuses false structural claims and different witnesses', () => {
  const report = {
    format:'columnproof-query-explanation-v1', moves:'', receipt_sha256:'0'.repeat(64),
    status:'inconclusive', checked:0, unknown:2, obligations:2,
    root:{range:[-42,42],status:'inconclusive',thresholds:[
      {moves:'',threshold:-42,expected:true,verdict:'unknown'},
      {moves:'',threshold:43,expected:false,verdict:'unknown'},
    ]},
    alternatives:Array.from({length:7},(_,i)=>({column:i+1,range:null,status:'not-reported',thresholds:[]})),
    recommendation:{column:4,status:'not-independently-proved'},
  };
  assert.deepEqual(queryReport(JSON.stringify(report),''),report);
  assert.throws(()=>queryReport(JSON.stringify(report),'4'),/different witness/);
  for (const change of [
    r => { r.root.range=[0,0]; },
    r => { r.checked=2; },
    r => { r.alternatives[0].column=2; },
    r => { r.recommendation.status='verified-optimal'; },
    r => { r.root.thresholds[1].threshold=-42; },
  ]) {
    const bad=structuredClone(report);
    change(bad);
    assert.throws(()=>queryReport(JSON.stringify(bad),''));
  }
});

test('query reports reject mutually contradictory verified parent and child bounds', () => {
  const row = (moves, range, child = false) => {
    const [lo, hi] = child ? [-range[1], -range[0]] : range;
    return { range, status:'verified', thresholds:[[lo,true],[hi+1,false]].map(([k,holds]) =>
      ({moves,threshold:moves.length%2 ? 1-k : k,expected:moves.length%2 ? !holds : holds,verdict:'verified'})) };
  };
  const root = row('', [0,0]);
  const absent = i => ({column:i,range:null,status:'not-reported',thresholds:[]});
  const make = (alternatives, recommendation) => {
    const obligations = 2 + alternatives.reduce((sum,a)=>sum+a.thresholds.length,0);
    return {format:'columnproof-query-explanation-v1',moves:'',receipt_sha256:'0'.repeat(64),
      status:'verified-bounds',checked:obligations,unknown:0,obligations,root,alternatives,recommendation};
  };
  const good = make([{column:1,...row('1',[0,0],true)},...Array.from({length:6},(_,i)=>absent(i+2))],
    {column:1,status:'verified-optimal'});
  assert.deepEqual(queryReport(JSON.stringify(good),''),good);
  const tooHigh = make([{column:1,...row('1',[1,1],true)},...Array.from({length:6},(_,i)=>absent(i+2))],
    {column:1,status:'verified-optimal'});
  assert.throws(()=>queryReport(JSON.stringify(tooHigh),''),/contradict/);
  const allTooLow = make(Array.from({length:7},(_,i)=>({column:i+1,...row(String(i+1),[-2,-1],true)})),
    {column:1,status:'not-independently-proved'});
  assert.throws(()=>queryReport(JSON.stringify(allTooLow),''),/contradict/);
});
