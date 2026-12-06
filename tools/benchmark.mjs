import { readFile } from 'node:fs/promises';
import { performance } from 'node:perf_hooks';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';

if (!isMainThread) {
  const bytes = await readFile(new URL('../build/site/solver.wasm', import.meta.url));
  const { instance: { exports: engine } } = await WebAssembly.instantiate(bytes, { env: { clock_ms: () => performance.now() } });
  parentPort.on('message', ({ moves, budget }) => {
    new Uint8Array(engine.memory.buffer).set(new TextEncoder().encode(moves), engine.input());
    const pointer = engine.evaluate(moves.length, 0, budget, 7200000);
    const [kind, lower, upper, candidate, legal, optimal, nodes, hits, microseconds, stopped] = new Int32Array(engine.memory.buffer, pointer, 10);
    parentPort.postMessage({ kind, lower, upper, candidate, legal, optimal, nodes, hits, microseconds, stopped, bytes: engine.memory.buffer.byteLength });
  });
  parentPort.postMessage('loaded');
} else {
  const made = performance.now();
  const worker = new Worker(new URL(import.meta.url), { workerData: {} });
  function once() {
    return new Promise((resolve, reject) => {
      worker.once('message', resolve);
      worker.once('error', reject);
    });
  }
  await once();
  const loadMs = performance.now() - made;
  const cold = [];
  const warm = [];
  async function query(moves, budget) {
    const start = performance.now();
    const reply = once();
    worker.postMessage({ moves, budget });
    return { ...await reply, wall_ms: performance.now() - start };
  }
  for (const moves of process.argv.slice(2)) {
    cold.push({ moves, ...await query(moves, 1150) });
    warm.push({ moves, ...await query(moves, 1150) });
  }
  worker.postMessage({ moves: '4', budget: 1150 });
  const before = performance.now();
  await worker.terminate();
  console.log(JSON.stringify({
    schema: 1, platform: process.platform, runtime: process.version, arch: process.arch,
    load_ms: loadMs, cold, warm, cancellation_ms: performance.now() - before,
  }));
}
