// BR15.10, BR13.19: setup copies the key of OpenAI from .env and never shows it.
// The script runs in an invented project with invented keys, which is thrown away.
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const PWSH = execFileSync('pwsh', ['-NoProfile', '-Command', '(Get-Process -Id $PID).Path'], { encoding: 'utf8' }).trim();
const KEY = 'invented-key-of-dot-env';
const OTHER = 'invented-key-of-the-copy';

/** Runs setup in a new project with these two files; null leaves one out. */
function setup(dotEnv, dotEnvTest, times = 1) {
  const folder = mkdtempSync(join(tmpdir(), 'fairshare-setup-'));
  try {
    mkdirSync(join(folder, 'scripts'));
    for (const name of ['setup.ps1', 'common.ps1']) copyFileSync(join(ROOT, 'scripts', name), join(folder, 'scripts', name));
    if (dotEnv !== null) writeFileSync(join(folder, '.env'), dotEnv);
    if (dotEnvTest !== null) writeFileSync(join(folder, '.env.test'), dotEnvTest);
    let text = '';
    for (let round = 0; round < times; round += 1) {
      const options = ['-NoProfile', '-NonInteractive', '-File', join(folder, 'scripts', 'setup.ps1')];
      const { status, stdout, stderr } = spawnSync(PWSH, options, { cwd: folder, encoding: 'utf8', env: { ...process.env, NO_COLOR: '1' } });
      text = stdout + stderr;
      assert.equal(status, 0, text);
      assert.ok(!text.includes(KEY) && !text.includes(OTHER), 'a key was shown');
    }
    if (dotEnv === null) assert.ok(!existsSync(join(folder, '.env')));
    else assert.equal(readFileSync(join(folder, '.env'), 'utf8'), dotEnv);
    return { text, saved: readFileSync(join(folder, '.env.test'), 'utf8').split('\n') };
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}
const keysIn = (saved) => saved.filter((line) => line.includes('OPENAI_API_KEY'));
const COPIED = /^Copied from \.env: OPENAI_API_KEY\r?$/m;

test('BR15.10 an empty or missing key is copied from .env, and only its name is shown', () => {
  for (const before of ['OPENAI_API_KEY=\n', 'OPENAI_API_KEY="" # later\n', 'INVENTED=test\n', null]) {
    const { text, saved } = setup(`A=1\nOPENAI_API_KEY=${KEY}\nB=2\n`, before);
    assert.deepEqual(keysIn(saved), [`OPENAI_API_KEY=${KEY}`]);
    assert.match(text, COPIED);
    assert.doesNotMatch(text, /(?:Added|filled in).*OPENAI_API_KEY/);
    assert.ok(!saved.includes('A=1') && !saved.includes('B=2'));
  }
});

test('BR15.10 the last line of .env counts, with its quotation marks', () => {
  const { saved } = setup(`OPENAI_API_KEY=old\nexport OPENAI_API_KEY="${KEY}"\n`, 'OPENAI_API_KEY=\n');
  assert.deepEqual(keysIn(saved), [`OPENAI_API_KEY="${KEY}"`]);
});

test('BR15.10 a key that is there is never replaced', () => {
  const { text, saved } = setup(`OPENAI_API_KEY=${KEY}\n`, `OPENAI_API_KEY=${OTHER}\n`);
  assert.deepEqual(keysIn(saved), [`OPENAI_API_KEY=${OTHER}`]);
  assert.doesNotMatch(text, /Copied/);
});

test('without a key in .env it has to be filled in by hand', () => {
  for (const dotEnv of [null, '', 'OPENAI_API_KEY=\n']) {
    const { text, saved } = setup(dotEnv, null);
    assert.deepEqual(keysIn(saved), ['OPENAI_API_KEY=']);
    assert.match(text, /Still to be filled in by hand, in \.env\.test: OPENAI_API_KEY,/);
    assert.doesNotMatch(text, /Copied/);
  }
});

test('BR13.19 the key of Gemini is needed only for the way back', () => {
  const { text, saved } = setup(null, null);
  assert.match(text, /^Needed only for the way back to Gemini, in \.env\.test: GEMINI_API_KEY\r?$/m);
  assert.doesNotMatch(text, /by hand.*GEMINI/);
  assert.ok(saved.includes('GEMINI_API_KEY='));
});

test('a second run copies and adds nothing', () => {
  const { text, saved } = setup(`OPENAI_API_KEY=${KEY}\n`, null, 2);
  assert.match(text, /\.env\.test was already complete\./);
  assert.doesNotMatch(text, /Copied|Added/);
  assert.equal(keysIn(saved).length, 1);
});

test('the script has only ASCII signs, so that every PowerShell reads it the same way', () => {
  assert.doesNotMatch(readFileSync(join(ROOT, 'scripts/setup.ps1'), 'utf8'), /[^\x00-\x7f]/);
});

test('BR13.19 .env.example names every AI setting that compose.yaml passes on, without a value', () => {
  const example = readFileSync(join(ROOT, '.env.example'), 'utf8');
  const compose = readFileSync(join(ROOT, 'compose.yaml'), 'utf8');
  const names = [...compose.matchAll(/\$\{(FAIRSHARE_AI\w*|\w*(?:OPENAI|GEMINI)\w*)/g)].map(([, name]) => name);
  assert.equal(names.length, 6);
  for (const name of names) assert.match(example, new RegExp(`^#?${name}=$`, 'm'));
});
