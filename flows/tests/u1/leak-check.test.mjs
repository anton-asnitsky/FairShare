// scripts/check-leaks.mjs, in an invented project that is thrown away (NFR4, BR11.8).
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const SCRIPT = fileURLToPath(new URL('../../../scripts/check-leaks.mjs', import.meta.url));
// Put together here, so that this file does not look like a leak itself.
const TOKEN = ['123456789', 'A'.repeat(35)].join(':');
const KEY = `AI${'za'}${'b'.repeat(35)}`;
const GOOGLE_CLIENT = `12345678-${'c'.repeat(32)}.apps.${'googleusercontent'}.com`;
const GOOGLE_SECRET = `GOC${'SPX-'}${'d'.repeat(28)}`;
const ADDRESS = ['someone', 'mail.test'].join('@');

function inProject(files, work) {
  const folder = mkdtempSync(join(tmpdir(), 'fairshare-leaks-'));
  const git = (...args) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t', ...args], { cwd: folder, stdio: 'pipe' });
  const write = (name, content) => {
    mkdirSync(join(folder, name, '..'), { recursive: true });
    writeFileSync(join(folder, name), content);
  };
  const check = (...options) => {
    const { status, stdout, stderr } = spawnSync('node', [SCRIPT, ...options], { cwd: folder, encoding: 'utf8' });
    return { status, text: stdout + stderr };
  };
  try {
    git('init', '-q');
    write('.gitignore', '.env\nprivate/\n');
    for (const [name, content] of Object.entries(files)) write(name, content);
    return work({ git, write, check });
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

test('NFR4 a project without secrets passes', () => {
  inProject({ 'docs/a.md': 'Write to admin@fairshare.example, port 127.0.0.1:8040' }, ({ check }) => {
    assert.equal(check('--history').status, 0);
  });
});

test('NFR4 keys, addresses, user paths and private files are found, and never shown', () => {
  const files = {
    'fairshare/a.py': `x = "${TOKEN}"`, 'flows/b.json': `{"k": "${KEY}"}`, 'docs/c.md': `\nWrite to ${ADDRESS}`,
    'scripts/d.ps1': ['C:', 'Users', 'somebody'].join('\\'), 'links.json': '[]',
  };
  inProject(files, ({ check }) => {
    const { status, text } = check();
    assert.equal(status, 1);
    for (const place of ['fairshare/a.py:1: Telegram', 'flows/b.json:1: Google', 'docs/c.md:2: Email', 'scripts/d.ps1:1: Local', 'links.json: a private file']) {
      assert.ok(text.includes(place), place);
    }
    for (const value of [TOKEN, KEY, ADDRESS]) assert.ok(!text.includes(value));
  });
});

test('NFR4 the real values of this PC are found anywhere', () => {
  const files = {
    '.env': 'FAIRSHARE_SECRET="invented-value-1"\nFAIRSHARE_PORT=8040\nCOMMITTEE_HEAD_TELEGRAM_ID=900000456\n',
    'private/links.json': '[{"telegramAccount": "900000123", "residentId": "res-01"}]',
    'a.txt': 'invented-value-1', 'aidlc/b.md': 'account 900000123', 'c.txt': '8040', 'd.txt': '900000456',
  };
  inProject(files, ({ check }) => {
    const { status, text } = check();
    assert.equal(status, 1);
    assert.ok(text.includes('a.txt:1: a private value') && text.includes('aidlc/b.md:1: a private value'));
    assert.ok(text.includes('d.txt:1: a private value') && !text.includes('c.txt'));
    assert.equal(check('--patterns-only').status, 0);
  });
});

test('NFR4 a Google sign-in value and a resident address are found, and never shown', () => {
  const files = {
    '.env': 'GMAIL_CLIENT_ID=invented-client-7\n',
    'private/addresses.json': `{"res-01": "${ADDRESS}"}`,
    'aidlc/a.md': `Written to ${ADDRESS.toUpperCase()}`, 'aidlc/b.md': GOOGLE_CLIENT, 'aidlc/c.md': GOOGLE_SECRET,
    'aidlc/d.md': 'invented-client-7', 'addresses.json': '{}',
  };
  inProject(files, ({ check }) => {
    const { status, text } = check();
    assert.equal(status, 1);
    for (const place of ['a.md:1: a private value', 'b.md:1: Google sign-in', 'c.md:1: Google sign-in', 'd.md:1: a private value', '\naddresses.json: a private file']) {
      assert.ok(`\n${text}`.includes(place), place);
    }
    for (const value of [GOOGLE_CLIENT, GOOGLE_SECRET, ADDRESS, ADDRESS.toUpperCase()]) assert.ok(!text.includes(value));
  });
});

test('NFR4 a secret that was committed and removed again is still found', () => {
  inProject({ 'a.txt': TOKEN }, ({ git, write, check }) => {
    git('add', '.');
    git('commit', '-qm', 'one');
    write('a.txt', 'clean');
    git('commit', '-qam', 'two');
    assert.equal(check().status, 0);
    assert.equal(check('--history').status, 1);
  });
});
