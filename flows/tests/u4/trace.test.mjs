// Every rule and every requirement of U4 is named in the code and in a test.
// A name proves little alone; it shows at once what was forgotten.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const RECORD = 'aidlc/spaces/default/intents/261230-full-version';
// Installing part 2 is done by hand; the guide is what is built for it.
const IN_THE_GUIDE = ['BR20.2'];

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

const rules = read(`${RECORD}/construction/u4-notices-and-reminder/functional-design/rules.md`)
  .split(/^ {2}- id: /m)
  .slice(1)
  .map((rule) => ({ id: /^BR[\d.]+/.exec(rule)[0], sources: /source: \[(.*?)\]/.exec(rule)[1].split(', ') }));
const ids = rules.map(({ id }) => id);

test('every rule of U4 is named in the code and in a test', () => {
  assert.equal(ids.length, 34);
  assert.deepEqual(without(ids, all('fairshare')), IN_THE_GUIDE, 'without code');
  assert.deepEqual(without(ids, all('tests/u4', 'flows/tests/u4')), [], 'without a test');
});

test('every functional requirement of U4 is behind a rule', () => {
  const map = read(`${RECORD}/inception/units-generation/unit-of-work-story-map.md`);
  const wanted = [...map.matchAll(/^\| (FR[\d.]+) \| U4/gm)].map(([, id]) => id);
  const covered = new Set(rules.flatMap(({ sources }) => sources));
  assert.equal(wanted.length, 20);
  assert.deepEqual(wanted.filter((id) => !covered.has(id)), []);
});
