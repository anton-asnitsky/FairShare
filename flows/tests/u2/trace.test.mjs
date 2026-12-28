// Every rule and every requirement of U2 is named in the code and in a test.
// A name proves little alone; it shows at once what was forgotten.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const RECORD = 'aidlc/spaces/default/intents/261227-fault-to-split';
const OF_THE_FLOWS = ['BR5.6', 'BR5.7', 'BR5.8', 'BR5.9', 'BR10.7', 'BR11.13'];

const read = (path) => readFileSync(join(ROOT, path), 'utf8');
const all = (...folders) =>
  folders
    .flatMap((folder) =>
      readdirSync(join(ROOT, folder), { recursive: true, withFileTypes: true })
        .filter((entry) => entry.isFile() && /\.(py|js|mjs)$/.test(entry.name) && entry.name !== 'trace.test.mjs')
        .map((entry) => readFileSync(join(entry.parentPath, entry.name), 'utf8')),
    )
    .join('\n');
const isNamed = (id, text) => {
  const plain = id.replace('.', '\\.');
  const inPython = id.toLowerCase().replace('.', '_');
  return new RegExp(`(?:${plain}|${inPython})(?!\\d)`).test(text);
};
const without = (ids, text) => ids.filter((id) => !isNamed(id, text));

const SOURCE = read(`${RECORD}/construction/u2-signin-and-exceptions/functional-design/rules.md`);
const rules = SOURCE.split(/^ {2}- id: /m)
  .slice(1)
  .map((rule) => ({ id: /^BR[\d.]+/.exec(rule)[0], sources: /source: \[(.*?)\]/.exec(rule)[1].split(', ') }));
const ids = rules.map(({ id }) => id);
const TESTS = all('tests', 'flows/tests');

test('every rule of U2 is named in the code and in a test', () => {
  assert.ok(ids.length > 40);
  // The guide says how to choose the first case number, so BR11.16 is also a setting.
  assert.deepEqual(without(ids, all('fairshare', 'flows/src')), [], 'without code');
  assert.deepEqual(without(ids, TESTS), [], 'without a test');
});

test('every rule of U2 for the flows is named in their code and in a test', () => {
  assert.deepEqual(OF_THE_FLOWS.filter((id) => !ids.includes(id)), [], 'not a rule');
  assert.deepEqual(without(OF_THE_FLOWS, all('flows/src')), [], 'without code');
  assert.deepEqual(without(OF_THE_FLOWS, all('flows/tests/u2')), [], 'without a test');
});

test('every functional requirement of U2 is behind a rule', () => {
  const map = read(`${RECORD}/inception/units-generation/unit-of-work-story-map.md`);
  const wanted = [...map.matchAll(/^\| (FR[\d.]+) \| (?:U1; )?U2/gm)].map(([, id]) => id);
  const covered = new Set(rules.flatMap(({ sources }) => sources));
  assert.ok(wanted.length > 30);
  assert.deepEqual(wanted.filter((id) => !covered.has(id)), []);
});
