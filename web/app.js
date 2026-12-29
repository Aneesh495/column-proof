import { WIDTH, HEIGHT, append, children, inspect, match, scoreText, session, textImport } from './game.js';

import { queryReport } from './query-report.js';

const byId = id => document.getElementById(id);
const storageKey = 'column-proof/game/1';
const columns = [];
const slots = [];
let game = match();
let playing = true;
let analysis;
let source;
let request;
let worker;
let nonce = 0;
let focusColumn = 3;
let proof;
const proofCache = new Map();
let proofTrail = [];
let preferredBranch = new Map();

try {
  const saved = localStorage.getItem(storageKey);
  if (saved && saved.length <= 65536) {
    game = session(JSON.parse(saved));
    playing = !game.cursor;
  }
} catch {
  byId('notice').textContent = 'Saved game could not be restored.';
}

for (let col = 0; col < WIDTH; col += 1) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'column';
  button.dataset.column = String(col + 1);
  const label = document.createElement('span');
  label.className = 'coordinate mono';
  label.textContent = String(col + 1);
  label.setAttribute('aria-hidden', 'true');
  button.append(label);
  slots[col] = [];
  for (let row = HEIGHT - 1; row >= 0; row -= 1) {
    const cell = document.createElement('span');
    cell.className = 'slot';
    cell.setAttribute('aria-hidden', 'true');
    button.append(cell);
    slots[col][row] = cell;
  }
  button.addEventListener('focus', () => {
    focusColumn = col;
    setTabStops();
  });
  button.addEventListener('click', () => userDrop(col + 1));
  columns.push(button);
}
byId('board').replaceChildren(...columns);
setTabStops();

function setTabStops() {
  for (const [col, button] of columns.entries()) button.tabIndex = col === focusColumn ? 0 : -1;
}

function save() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(game));
  } catch {
    byId('notice').textContent = 'Autosave is unavailable. Export the game to keep it.';
  }
}

function cancel() {
  if (!request) return;
  request = undefined;
  worker?.terminate();
  worker = undefined;
}

function showError(message) {
  byId('notice').textContent = message;
}

function workerRequest(profile, intent) {
  if (request) cancel();
  try {
    if (!worker) {
      worker = new Worker(new URL('./engine.js', import.meta.url), { type: 'module' });
      worker.onmessage = handleAnswer;
      worker.onerror = () => {
        cancel();
        playing = false;
        showError('The engine stopped. Use Play here to retry.');
        render();
      };
    }
    request = { id: ++nonce, moves: game.cursor, intent };
    worker.postMessage({ id: request.id, moves: request.moves, profile });
  } catch {
    cancel();
    playing = false;
    showError('The browser could not start a local worker.');
  }
  render();
}

function handleAnswer(event) {
  const { id, answer, error } = event.data;
  if (!request || request.id !== id || request.moves !== game.cursor) return;
  const { intent } = request;
  request = undefined;
  if (error) {
    playing = false;
    showError(error);
    render();
  } else if (intent === 'analysis') {
    analysis = answer;
    render();
  } else if (answer.candidate && playing && inspect(game.cursor).toMove !== game.side) {
    try {
      add(answer.candidate);
      source = answer.status === 'heuristic' ? 'Engine played a heuristic move.' :
        (answer.optimal & (1 << (answer.candidate - 1))) ? 'Engine played a proved optimal move.' :
          'Engine played a candidate within its search budget.';
    } catch (error) {
      playing = false;
      showError(error.message);
    }
    render();
  } else {
    playing = false;
    showError('The engine returned no legal move. Review the position or start a new game.');
    render();
  }
}

function schedule() {
  render();
  const board = inspect(game.cursor);
  if (playing && board.toMove && board.toMove !== game.side && !request) workerRequest(game.level, 'bot');
}

function add(column) {
  const parent = game.cursor;
  append(game, column);
  preferredBranch.set(parent, game.cursor);
  analysis = undefined;
  source = undefined;
  save();
}

function userDrop(column) {
  const board = inspect(game.cursor);
  if (!playing || game.side !== board.toMove || board.stack[column - 1].length === HEIGHT) return;
  try {
    cancel();
    add(column);
    schedule();
  } catch (error) {
    showError(error.message);
    render();
  }
}

function review(position) {
  cancel();
  if (position) preferredBranch.set(position.slice(0, -1), position);
  game.cursor = position;
  playing = false;
  analysis = undefined;
  source = undefined;
  save();
  render();
}

function branchNext(position) {
  const list = children(game, position);
  const selected = preferredBranch.get(position);
  return list.includes(selected) ? selected : list[0];
}

function renderBoard(board) {
  byId('ruby-role').textContent = game.side === 1 ? 'You · First' : 'Engine · First';
  byId('amber-role').textContent = game.side === 2 ? 'You · Second' : 'Engine · Second';
  byId('ruby').setAttribute('aria-pressed', String(game.side === 1));
  byId('amber').setAttribute('aria-pressed', String(game.side === 2));
  byId('level').value = game.level;
  const player = board.toMove === 1 ? 'Ruby' : 'Amber';
  let title = playing ? `${player} to play` : 'Reviewing';
  if (request?.intent === 'bot') title = 'Engine thinking…';
  if (board.draw) title = 'Draw';
  if (board.winner) title = board.winner === 1 ? 'Ruby wins' : 'Amber wins';
  byId('turn').textContent = title;
  byId('turn').dataset.side = String(board.winner || board.toMove);
  for (const [col, button] of columns.entries()) {
    const height = board.stack[col].length;
    const open = playing && board.toMove === game.side && height < HEIGHT;
    const summary = board.stack[col].map(side => side === 1 ? 'Ruby' : 'Amber').join(', ');
    button.setAttribute('aria-disabled', String(!open));
    button.setAttribute('aria-label', `Column ${col + 1}, ${summary || 'empty'}${height === HEIGHT ? ', full' : ''}`);
    for (const [row, cell] of slots[col].entries()) {
      const side = board.stack[col][row] || 0;
      const latest = board.last?.[0] === col && board.last[1] === row;
      const winning = board.line.some(([x, y]) => x === col && y === row);
      cell.className = ['slot', side === 1 ? 'first' : side === 2 ? 'second' : '', latest ? 'last' : '', winning ? 'winning' : '', open && row === height ? 'target' : ''].filter(Boolean).join(' ');
    }
  }
}

function renderAnalysis() {
  const checking = request?.intent === 'analysis';
  const waiting = request?.intent === 'bot';
  byId('analyze').textContent = checking ? 'Cancel analysis' : 'Analyze position';
  byId('analyze').disabled = waiting;
  const status = byId('analysis-status');
  const text = byId('analysis-text');
  const alternatives = byId('alternatives');
  alternatives.replaceChildren();
  alternatives.hidden = true;
  status.textContent = checking ? 'Searching' : 'Ready';
  status.dataset.kind = checking ? 'working' : '';
  text.textContent = source || 'Check the position for a win, draw, or loss under optimal play.';
  if (!analysis || checking) return;
  status.textContent = analysis.status === 'exact' ? 'Exact value' : 'Bounded';
  status.dataset.kind = analysis.status;
  const ply = game.cursor.length;
  const fmt = score => scoreText(score, ply);
  const origin = analysis.provenance === 'verified-opening' ? 'Opening certificate' : 'Local search';
  const candidate = analysis.candidate;
  const proved = candidate && (analysis.optimal & (1 << (candidate - 1)));
  const result = analysis.lo === analysis.hi ? fmt(analysis.lo) : `${fmt(analysis.lo)} to ${fmt(analysis.hi)}`;
  const recommendation = candidate ? ` ${proved ? 'Optimal' : 'Candidate'} column ${candidate}.` : '';
  const latency = analysis.nodes ? ` · ${analysis.time < 1000 ? '<1' : Math.round(analysis.time / 1000)}\u00a0ms` : '';
  text.textContent = `${result}.${recommendation} ${origin}${latency}.`;
  if (!analysis.alternatives.length) return;
  alternatives.hidden = false;
  for (const entry of analysis.alternatives) {
    const chip = document.createElement('span');
    chip.className = 'score-chip';
    chip.dataset.optimal = String(entry.proved);
    const exact = entry.lower === entry.upper;
    const label = exact ? (entry.lower ? `${entry.lower > 0 ? 'W' : 'L'}${43 - Math.abs(entry.lower) - ply}` : 'D') : '?';
    chip.textContent = `${entry.column} ${label}`;
    chip.title = exact ? `Column ${entry.column}: ${fmt(entry.lower)}` : `Column ${entry.column}: unresolved`;
    alternatives.append(chip);
  }
}

function trailButton(label, position, title) {
  const item = document.createElement('button');
  item.type = 'button';
  item.className = 'chip mono';
  item.textContent = label;
  item.title = title;
  item.setAttribute('aria-current', position === game.cursor ? 'step' : 'false');
  item.addEventListener('click', () => review(position));
  return item;
}

function renderReplay() {
  const cursor = game.cursor;
  const future = branchNext(cursor);
  byId('move-count').textContent = `Move ${cursor.length} / 42`;
  byId('start').disabled = !cursor;
  byId('previous').disabled = !cursor;
  byId('next').disabled = !future;
  byId('end').disabled = !future;
  byId('resume').disabled = !inspect(cursor).toMove || (playing && request?.intent !== 'bot');
  byId('resume').textContent = request?.intent === 'bot' ? 'Pause' : 'Play here';
  const trail = [trailButton('Start', '', 'Empty board')];
  for (let ply = 1; ply <= cursor.length; ply += 1) {
    trail.push(trailButton(`${ply}·${cursor[ply - 1]}`, cursor.slice(0, ply), `Move ${ply}, column ${cursor[ply - 1]}`));
  }
  byId('trail').replaceChildren(...trail);
  const continuations = children(game);
  byId('variants').textContent = continuations.length ? `${continuations.length} next` : '';
  byId('branches').hidden = !continuations.length;
  byId('branches').replaceChildren(...continuations.map(next => trailButton(`↳ Col ${next.at(-1)}`, next, `Review column ${next.at(-1)}`)));
}

function render() {
  renderBoard(inspect(game.cursor));
  renderAnalysis();
  renderReplay();
}

function reset(replacement) {
  cancel();
  game = replacement;
  preferredBranch = new Map();
  analysis = undefined;
  source = undefined;
  showError('');
  save();
  schedule();
}

byId('new-button').addEventListener('click', () => {
  playing = true;
  reset(match(game.side, game.level));
});
for (const [id, side] of [['ruby', 1], ['amber', 2]]) {
  byId(id).addEventListener('click', () => {
    if (game.side === side) return;
    cancel();
    game.side = side;
    save();
    schedule();
  });
}
byId('level').addEventListener('change', event => {
  cancel();
  game.level = event.target.value;
  save();
  schedule();
});
byId('start').addEventListener('click', () => review(''));
byId('previous').addEventListener('click', () => review(game.cursor.slice(0, -1)));
byId('next').addEventListener('click', () => review(branchNext(game.cursor) || game.cursor));
byId('end').addEventListener('click', () => {
  let last = game.cursor;
  for (let next; (next = branchNext(last));) last = next;
  review(last);
});
byId('resume').addEventListener('click', () => {
  if (request?.intent === 'bot') {
    cancel();
    playing = false;
    render();
  } else {
    // A pending review search must not occupy the worker on the engine's turn.
    if (request?.intent === 'analysis' && inspect(game.cursor).toMove !== game.side) cancel();
    playing = true;
    schedule();
  }
});
byId('analyze').addEventListener('click', () => {
  if (request?.intent === 'analysis') {
    cancel();
    render();
  } else workerRequest('analysis', 'analysis');
});
byId('rules-button').addEventListener('click', () => byId('rules-dialog').showModal());
byId('import-button').addEventListener('click', () => {
  byId('import-error').textContent = '';
  byId('import-text').value = '';
  byId('import-file').value = '';
  byId('import-dialog').showModal();
});
byId('import-close').addEventListener('click', () => byId('import-dialog').close());
byId('import-file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 65536) throw new Error('The game file is over 64 KB.');
    byId('import-text').value = await file.text();
    byId('import-error').textContent = '';
  } catch (error) {
    byId('import-error').textContent = error.message;
  }
});
byId('import-form').addEventListener('submit', event => {
  event.preventDefault();
  try {
    const imported = textImport(byId('import-text').value, game.side, game.level);
    playing = false;
    reset(imported);
    byId('import-dialog').close();
    showError('Position loaded in replay mode.');
  } catch (error) {
    byId('import-error').textContent = error.message;
  }
});
byId('export').addEventListener('click', () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(game)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'column-proof.game.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
});
byId('copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(game.cursor);
    showError('Moves copied.');
  } catch {
    showError('Clipboard unavailable. Export the game to save the moves.');
  }
});
document.addEventListener('keydown', event => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.repeat ||
      document.querySelector('dialog[open]') || ['INPUT', 'TEXTAREA', 'SELECT'].includes(event.target.tagName)) return;
  if (/^[1-7]$/.test(event.key)) {
    event.preventDefault();
    userDrop(Number(event.key));
  } else if (columns.includes(document.activeElement) && ['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
    event.preventDefault();
    if (event.key === 'Home') focusColumn = 0;
    else if (event.key === 'End') focusColumn = WIDTH - 1;
    else focusColumn = (focusColumn + WIDTH + (event.key === 'ArrowLeft' ? -1 : 1)) % WIDTH;
    columns[focusColumn].focus();
  }
});

function renderProof() {
  const claim = proof.claims[proofTrail.at(-1)];
  const board = inspect(claim.moves);
  const comparison = claim.holds ? 'at least' : 'below';
  const reason = {
    branch: claim.holds ? 'One winning continuation suffices for this bound' : 'Every legal continuation is covered',
    terminal: 'The game has ended',
    scalar: 'Checked by independent grid minimax',
    search: 'Checked by independent search',
  }[claim.rule];
  byId('proof-summary').textContent = `Side-to-move score is ${comparison} ${claim.threshold}. ${reason}.`;
  byId('proof-position').textContent = claim.moves || 'Empty board';
  const preview = byId('proof-grid');
  preview.setAttribute('aria-label', `Position ${claim.moves || 'empty board'}`);
  const cells = [];
  for (let row = HEIGHT - 1; row >= 0; row -= 1) {
    for (let col = 0; col < WIDTH; col += 1) {
      const cell = document.createElement('i');
      cell.className = `slot ${['', 'first', 'second'][board.stack[col][row] || 0]}`;
      cells.push(cell);
    }
  }
  preview.replaceChildren(...cells);
  const options = [];
  for (const id of claim.children) {
    const item = document.createElement('button');
    item.className = 'button secondary';
    item.textContent = `Column ${proof.claims[id].moves.at(-1)}`;
    item.addEventListener('click', () => {
      proofTrail.push(id);
      renderProof();
    });
    options.push(item);
  }
  byId('proof-choices').replaceChildren(...options);
  byId('proof-back').disabled = proofTrail.length < 2;
}

byId('proof-button').addEventListener('click', async () => {
  const requested = game.cursor;
  const path = requested.length <= 1 ? './opening-proof.json' : './proof.json';
  try {
    if (!proofCache.has(path)) {
      const response = await fetch(path);
      if (!response.ok) throw new Error('The proof is unavailable.');
      proofCache.set(path, await response.json());
    }
    if (requested !== game.cursor || byId('proof-dialog').open) return;
    proof = proofCache.get(path);
    const exact = proof.positions.find(position => position.moves === requested);
    const shown = exact ?? proof.positions[0];
    byId('proof-title').textContent = exact ? 'Position proof' : 'Example proof';
    proofTrail = [shown.lower];
    const tabs = [shown.lower, shown.upper].map(root => {
      const tab = document.createElement('button');
      tab.className = 'button secondary';
      tab.textContent = proof.claims[root].holds ? 'Lower bound' : 'Upper bound';
      tab.addEventListener('click', () => {
        proofTrail = [root];
        renderProof();
      });
      return tab;
    });
    byId('proof-bounds').replaceChildren(...tabs);
    renderProof();
    byId('proof-dialog').showModal();
  } catch (error) {
    showError(error.message);
  }
});
byId('proof-back').addEventListener('click', () => {
  if (proofTrail.length > 1) proofTrail.pop();
  renderProof();
});

byId('query-report-button').addEventListener('click', () => {
  byId('query-report-text').value = '';
  byId('query-report-error').textContent = '';
  byId('query-report-summary').textContent = '';
  byId('query-report-rows').replaceChildren();
  byId('query-report-dialog').showModal();
});
byId('query-report-close').addEventListener('click', () => byId('query-report-dialog').close());
byId('query-report-form').addEventListener('submit', event => {
  event.preventDefault();
  byId('query-report-summary').textContent = '';
  byId('query-report-rows').replaceChildren();
  byId('query-report-error').textContent = '';
  try {
    const report = queryReport(byId('query-report-text').value, game.cursor);
    const candidate = report.recommendation;
    byId('query-report-summary').textContent =
      `Recorded report: ${report.checked} checked, ${report.unknown} unknown. ` +
      (candidate.column === null ? 'No recorded recommendation.' :
        `Column ${candidate.column}: ${candidate.status === 'verified-optimal' ?
          'recorded optimal claim' : 'not independently proved in the report'}.`);
    for (const [label, row] of [['Root', report.root], ...report.alternatives.map(a => [`Column ${a.column}`, a])]) {
      const entry = document.createElement('li');
      entry.textContent = `${label}: ${row.range ? row.range.join(' to ') : 'not reported'} · recorded ${row.status}`;
      byId('query-report-rows').append(entry);
    }
  } catch (error) {
    byId('query-report-error').textContent = error.message;
  }
});

schedule();
