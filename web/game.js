export const WIDTH = 7;
export const HEIGHT = 6;
export const LIMIT = 1024;
export const VERSION = 1;
const directions = [[1, 0], [0, 1], [1, 1], [1, -1]];

export function inspect(moves) {
  if (typeof moves !== 'string' || !/^[1-7]{0,42}$/.test(moves)) {
    throw new Error('Use up to 42 column digits from 1 to 7.');
  }
  const stack = Array.from({ length: WIDTH }, () => []);
  let winner = 0;
  let line = [];
  let last = null;
  for (const [ply, digit] of [...moves].entries()) {
    if (winner) throw new Error(`Move ${ply + 1} follows a win.`);
    const col = Number(digit) - 1;
    const row = stack[col].length;
    if (row >= HEIGHT) throw new Error(`Column ${digit} is full at move ${ply + 1}.`);
    const side = (ply % 2) + 1;
    stack[col].push(side);
    last = [col, row];
    for (const [dx, dy] of directions) {
      const run = [[col, row]];
      for (const sign of [-1, 1]) {
        for (let step = 1; step < 7; step += 1) {
          const x = col + dx * step * sign;
          const y = row + dy * step * sign;
          if (stack[x]?.[y] !== side) break;
          run.push([x, y]);
        }
      }
      if (run.length >= 4) {
        winner = side;
        line.push(...run);
      }
    }
  }
  const draw = !winner && moves.length === WIDTH * HEIGHT;
  return {
    stack, winner, draw, last, line,
    toMove: winner || draw ? 0 : (moves.length % 2) + 1,
  };
}

export function match(side = 1, level = 'club') {
  return { version: VERSION, side, level, nodes: [''], cursor: '' };
}

export function session(value) {
  if (typeof value !== 'object' || Array.isArray(value) || !value || value.version !== VERSION ||
      ![1, 2].includes(value.side) || !['casual', 'club', 'solver'].includes(value.level) ||
      !Array.isArray(value.nodes) || !value.nodes.length || value.nodes.length > LIMIT) {
    throw new Error('Unsupported or oversized game file.');
  }
  const nodes = new Set(value.nodes);
  if (nodes.size !== value.nodes.length || !nodes.has('') || !nodes.has(value.cursor)) {
    throw new Error('Replay is missing its root or selected position.');
  }
  for (const history of nodes) {
    inspect(history);
    if (history && !nodes.has(history.slice(0, -1))) throw new Error('A branch is missing its parent.');
  }
  return { version: VERSION, side: value.side, level: value.level, nodes: [...nodes], cursor: value.cursor };
}

export function textImport(input, side, level) {
  const trimmed = input.trim();
  if (trimmed.length > 65536) throw new Error('The game file is over 64 KB.');
  if (trimmed.startsWith('{')) return session(JSON.parse(trimmed));
  const moves = trimmed.replace(/[\s,]+/g, '');
  inspect(moves);
  return { ...match(side, level), nodes: Array.from({ length: moves.length + 1 }, (_, ply) => moves.slice(0, ply)), cursor: moves };
}

export function append(game, col) {
  if (!Number.isInteger(col) || col < 1 || col > WIDTH) {
    throw new Error('Choose a single column from 1 to 7.');
  }
  const next = game.cursor + String(col);
  inspect(next);
  if (!game.nodes.includes(next)) {
    if (game.nodes.length >= LIMIT) throw new Error('Replay is full. Export it and start a new match.');
    game.nodes.push(next);
  }
  game.cursor = next;
}

export function children(game, parent = game.cursor) {
  return game.nodes.filter(node => node.length === parent.length + 1 && node.startsWith(parent)).sort();
}

export function scoreText(score, ply) {
  if (score === 0) return 'Draw';
  const distance = 43 - Math.abs(score) - ply;
  const outcome = score > 0 ? 'Win' : 'Loss';
  return distance ? `${outcome} in ${distance} ${distance === 1 ? 'ply' : 'plies'}` : outcome;
}
