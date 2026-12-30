import { inspect, HEIGHT } from './game.js';

const required = (condition, message) => { if (!condition) throw new Error(message); };
const validRange = range => Array.isArray(range) && range.length === 2 &&
  range.every(Number.isInteger) && range[0] >= -42 && range[1] <= 42 && range[0] <= range[1];

function intervalEvidence(row, moves, child = false) {
  required(row && Array.isArray(row.thresholds), 'Malformed interval report.');
  if (row.status === 'not-reported') {
    required(child && row.range === null && row.thresholds.length === 0, 'Malformed unexamined move.');
    return row;
  }
  required(validRange(row.range) && ['verified', 'inconclusive'].includes(row.status) &&
    row.thresholds.length === 2, 'Malformed recorded interval.');
  let [lo, hi] = child ? [-row.range[1], -row.range[0]] : row.range;
  const expected = [[lo, true], [hi + 1, false]].map(([k, holds]) =>
    moves.length % 2 ? [1 - k, !holds] : [k, holds]);
  const used = new Set();
  for (const t of row.thresholds) {
    required(t && t.moves === moves && Number.isInteger(t.threshold) && typeof t.expected === 'boolean' &&
      ['verified', 'unknown'].includes(t.verdict), 'Malformed threshold evidence.');
    const index = expected.findIndex(([k, holds]) => t.threshold === k && t.expected === holds);
    required(index >= 0 && !used.has(index), 'Threshold does not match the recorded interval.');
    used.add(index);
  }
  required(row.status === (row.thresholds.every(t => t.verdict === 'verified') ? 'verified' : 'inconclusive'),
    'Recorded interval status contradicts its thresholds.');
  return row;
}

export function queryReport(text, current) {
  required(typeof text === 'string' && text.length <= 65536, 'Query report is over 64 KB.');
  const report = JSON.parse(text);
  required(report && report.format === 'columnproof-query-explanation-v1' &&
    typeof report.moves === 'string' && /^[0-9a-f]{64}$/.test(report.receipt_sha256),
    'Unsupported native query explanation.');
  const board = inspect(report.moves);
  required(report.moves === current, 'This report is for a different witness. Import that move history first.');
  const root = intervalEvidence(report.root, current);
  const legal = board.toMove ? board.stack.flatMap((c, i) => c.length < HEIGHT ? [i + 1] : []) : [];
  required(Array.isArray(report.alternatives) && report.alternatives.length === legal.length,
    'Missing legal moves in query report.');
  const alternatives = report.alternatives.map((row, i) => {
    required(row && row.column === legal[i], 'Wrong or repeated legal column.');
    return intervalEvidence(row, current + row.column, true);
  });
  if (root.status === 'verified' && alternatives.length) {
    const proved = alternatives.filter(row => row.status === 'verified');
    required(proved.every(row => row.range[0] <= root.range[1]),
      'Verified child lower bound contradicts the root upper bound.');
    if (proved.length === alternatives.length) {
      required(Math.max(...proved.map(row => row.range[1])) >= root.range[0],
        'All verified child upper bounds contradict the root lower bound.');
    }
  }
  const all = [root, ...alternatives].flatMap(row => row.thresholds);
  const checked = all.filter(t => t.verdict === 'verified').length;
  required(report.checked === checked && report.unknown === all.length - checked &&
    report.obligations === all.length && report.status === (checked === all.length ? 'verified-bounds' : 'inconclusive'),
    'Recorded check summary disagrees with thresholds.');
  const recommendation = report.recommendation;
  required(recommendation && (legal.length ? legal.includes(recommendation.column) : recommendation.column === null),
    'Illegal recorded recommendation.');
  if (recommendation.status === 'verified-optimal') {
    const row = alternatives.find(a => a.column === recommendation.column);
    required(root.status === 'verified' && root.range[0] === root.range[1] &&
      row?.status === 'verified' && row.range[0] >= root.range[0], 'Recorded optimum lacks sufficient bounds.');
  } else {
    required(recommendation.status === (recommendation.column === null ? 'none' : 'not-independently-proved'),
      'Invalid recorded recommendation status.');
  }
  return report;
}
