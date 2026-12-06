let runtime;
function loadEngine() {
  runtime ??= fetch(new URL('./solver.wasm', import.meta.url))
    .then(response => {
      if (!response.ok) throw new Error('The solver file is unavailable.');
      return response.arrayBuffer();
    })
    .then(bytes => WebAssembly.instantiate(bytes, { env: { clock_ms: () => performance.now() } }))
    .then(({ instance }) => instance.exports)
    .catch(error => {
      runtime = undefined;
      throw error;
    });
  return runtime;
}

const opening = fetch(new URL('./opening.json', import.meta.url))
  .then(response => response.ok ? response.json() : null)
  .catch(() => null);

const budget = { casual: [1, 0, 0], club: [2, 0, 0], solver: [0, 700, 4600000], analysis: [0, 1150, 7200000] };

self.addEventListener('message', async event => {
  const { id, moves, profile } = event.data;
  try {
    if (!/^[1-7]{0,42}$/.test(moves) || !Object.hasOwn(budget, profile)) {
      throw new Error('Invalid solver request.');
    }
    const book = await opening;
    const lookup = budget[profile][0] === 0 && book?.entries?.[moves];
    if (lookup) {
      self.postMessage({ id, answer: { ...lookup, provenance: 'verified-opening', nodes: 0, hits: 0, time: 0 } });
      return;
    }
    const mod = await loadEngine();
    const buffer = new Uint8Array(mod.memory.buffer);
    buffer.set(new TextEncoder().encode(moves), mod.input());
    const pointer = mod.evaluate(moves.length, ...budget[profile]);
    const words = new Int32Array(mod.memory.buffer, pointer, 26);
    const [kind, lo, hi, candidate, legal, optimal, nodes, hits, time, stopped] = words;
    if (kind < 0) throw new Error('Illegal position.');
    const alternatives = [];
    for (let i = 0; i < 7; i += 1) {
      if (!(legal & (1 << i))) continue;
      alternatives.push({ column: i + 1, lower: words[10 + i * 2], upper: words[11 + i * 2], proved: Boolean(optimal & (1 << i)) });
    }
    self.postMessage({ id, answer: {
      status: ['heuristic', 'bounded', 'exact'][kind], provenance: 'wasm-search',
      lo, hi, candidate: candidate || null, optimal, nodes, hits, time, stopped: Boolean(stopped), alternatives,
    } });
  } catch (error) {
    self.postMessage({ id, error: error.message || 'Solver failed.' });
  }
});
