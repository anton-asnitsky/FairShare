// Builds the finished n8n files: node flows/build.mjs
// With --check it changes nothing and fails if a finished file is not up to date.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { flows } from './src/flows.mjs';

// One set for each bot, each with its own copy of the service (BR11.9).
export const SETS = {
  demo: { label: 'FairShare', serviceUrl: 'http://host.docker.internal:8040' },
  test: { label: 'FairShare test', serviceUrl: 'http://host.docker.internal:8041' },
};
const SOURCES = [
  flows,
  (await import('./src/problem.mjs')).problem, // the fifth flow; delete this line to leave it out
];

function finished(name, nodes) {
  const names = Object.keys(nodes);
  const connections = {};
  for (const [from, [, next]] of Object.entries(nodes)) {
    for (const to of next.flat()) if (!names.includes(to)) throw new Error(`${from} leads to ${to}, which is missing`);
    if (next.length) {
      connections[from] = { main: next.map((output) => output.map((to) => ({ node: to, type: 'main', index: 0 }))) };
    }
  }
  return {
    name,
    active: false,
    nodes: names.map((name, i) => ({ name, position: [(i % 6) * 240, Math.floor(i / 6) * 220], ...nodes[name][0] })),
    connections,
    settings: {
      executionOrder: 'v1',
      // n8n keeps nothing of the messages (BR11.8).
      saveDataErrorExecution: 'none',
      saveDataSuccessExecution: 'none',
      saveManualExecutions: false,
      saveExecutionProgress: false,
    },
  };
}

export function build() {
  const files = {};
  for (const [set, { label, serviceUrl }] of Object.entries(SETS)) {
    const sources = Object.assign({}, ...SOURCES.map((source) => source(serviceUrl)));
    for (const [name, nodes] of Object.entries(sources)) {
      const flow = finished(`${label}: ${name[0].toUpperCase()}${name.slice(1)}`, nodes);
      files[`ready/${set}/${name}.json`] = `${JSON.stringify(flow, null, 2)}\n`;
    }
  }
  return files;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const check = process.argv.includes('--check');
  for (const [file, content] of Object.entries(build())) {
    const url = new URL(`./${file}`, import.meta.url);
    const current = existsSync(url) ? readFileSync(url, 'utf8').replaceAll('\r\n', '\n') : '';
    if (current === content) continue;
    if (check) {
      console.error(`${file} is not up to date: run node flows/build.mjs`);
      process.exitCode = 1;
    } else {
      mkdirSync(new URL('.', url), { recursive: true });
      writeFileSync(url, content);
      console.log(`written: flows/${file}`);
    }
  }
}
