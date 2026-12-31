// scripts/check-leaks.mjs also knows the key of the experiment (NFR4, BR15.10).
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const SCRIPT = fileURLToPath(new URL('../../../scripts/check-leaks.mjs', import.meta.url));
// Put together here, so that this file does not look like a leak itself.
const KEY = `s${'k-proj-'}${'e'.repeat(40)}`;
const OTHER = `s${'k-ant-'}${'f'.repeat(40)}`;
const ADDRESS = ['someone', 'mail.test'].join('@');

function check(files) {
  const folder = mkdtempSync(join(tmpdir(), 'fairshare-leaks-'));
  try {
    execFileSync('git', ['init', '-q'], { cwd: folder });
    for (const [name, content] of Object.entries(files)) {
      mkdirSync(join(folder, name, '..'), { recursive: true });
      writeFileSync(join(folder, name), content);
    }
    const { status, stdout, stderr } = spawnSync('node', [SCRIPT, '--patterns-only'], { cwd: folder, encoding: 'utf8' });
    return { status, text: stdout + stderr };
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

test('NFR4 a key of OpenAI is found in results and logs, by its name and never shown', () => {
  const { status, text } = check({ 'experiment/results/start.json': `{"a": "${KEY}"}`, 'b.txt': OTHER });
  assert.equal(status, 1);
  assert.ok(text.includes('experiment/results/start.json:1: OpenAI key'));
  assert.ok(text.includes('b.txt:1: Other access key') && !text.includes('b.txt:1: OpenAI'));
  assert.ok(!text.includes(KEY) && !text.includes(OTHER));
});

test('NFR4 the experiment counts as our own folder, so an address in it is found', () => {
  assert.ok(check({ 'experiment/a.md': ADDRESS }).text.includes('experiment/a.md:1: Email address'));
});

test('NFR4 a word that only looks like the start of a key is no leak', () => {
  assert.equal(check({ 'experiment/a.md': `task-${'g'.repeat(40)} and sk-short` }).status, 0);
});
