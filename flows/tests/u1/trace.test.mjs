// Every rule and every requirement of U1 is named in the code and in a test.
// A name proves little alone; it shows at once what was forgotten.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const RECORD = 'aidlc/spaces/default/intents/261227-fault-to-split';
const read = (path) => readFileSync(join(ROOT, path), 'utf8');
const all = (...folders) =>
  folders
    .flatMap((folder) =>
      readdirSync(join(ROOT, folder), { recursive: true, withFileTypes: true })
        .filter((entry) => entry.isFile() && /\.(py|js|mjs)$/.test(entry.name) && entry.name !== 'trace.test.mjs')
        .map((entry) => readFileSync(join(entry.parentPath, entry.name), 'utf8')),
    )
    .join('\n');

const CODE = all('fairshare', 'flows/src');
const TESTS = all('tests/u1', 'flows/tests/u1');
const isNamed = (id, text) => {
  const plain = id.replace('.', '\\.');
  const inPython = id.toLowerCase().replace('.', '_');
  return new RegExp(`(?:${plain}|${inPython})(?!\\d)`).test(text);
};

// U2 replaces some rules of U1 and names the new ones instead.
const REPLACED = /^\*\*Rules of U1 that are replaced:\*\* (.*?)\. All others/m
  .exec(read(`${RECORD}/construction/u2-signin-and-exceptions/functional-design/rules.md`))[1]
  .split(/, | and /);

const rules = read(`${RECORD}/construction/u1-report-to-split/functional-design/rules.md`)
  .split(/^ {2}- id: /m)
  .slice(1)
  .map((rule) => ({ id: /^BR[\d.]+/.exec(rule)[0], sources: /source: \[(.*?)\]/.exec(rule)[1].split(', ') }));

test('every rule of U1 is named in the code and in a test', () => {
  assert.ok(rules.length > 60);
  assert.ok(REPLACED.length === 10 && REPLACED.every((id) => rules.some((rule) => rule.id === id)));
  const valid = rules.filter(({ id }) => !REPLACED.includes(id));
  assert.deepEqual(valid.filter(({ id }) => !isNamed(id, CODE)).map(({ id }) => id), [], 'without code');
  assert.deepEqual(valid.filter(({ id }) => !isNamed(id, TESTS)).map(({ id }) => id), [], 'without a test');
});

test('every functional requirement of U1 is behind a rule', () => {
  const map = read(`${RECORD}/inception/units-generation/unit-of-work-story-map.md`);
  const wanted = [...map.matchAll(/^\| (FR[\d.]+) \| U1/gm)].map(([, id]) => id);
  const covered = new Set(rules.flatMap(({ sources }) => sources));
  assert.ok(wanted.length > 40);
  assert.deepEqual(wanted.filter((id) => !covered.has(id)), []);
});

test('every success criterion of U1 is named in a test', () => {
  for (const id of ['AC1', 'AC2', 'AC3', 'AC4', 'AC5', 'AC6', 'AC10', 'AC11', 'AC13', 'AC14', 'AC15']) {
    assert.ok(isNamed(id, TESTS), id);
  }
});
