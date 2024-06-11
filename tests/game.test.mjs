import assert from 'node:assert/strict';
import { test } from 'node:test';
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
