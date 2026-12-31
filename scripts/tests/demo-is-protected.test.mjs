// BR16.1, NFR33: the main folder cannot change the demo copy.
// The scripts run in an invented project that is thrown away. A stand-in for Docker writes down each
// call; the real Docker cannot be found from there.
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const REFUSED = 'The demo has its own folder. This folder works only with the test copy.';
const SCRIPTS = readdirSync(join(ROOT, 'scripts')).filter((name) => name.endsWith('.ps1') && name !== 'common.ps1');
const EXTRA = { 'restore.ps1': ['-File', 'saved.json'] };
const PWSH = execFileSync('pwsh', ['-NoProfile', '-Command', '(Get-Process -Id $PID).Path'], { encoding: 'utf8' }).trim();
const read = (path) => readFileSync(join(ROOT, path), 'utf8');

const FILES = {
  'stand-in/docker.ps1': "Add-Content -LiteralPath $env:DOCKER_CALLS -Value ($args -join ' ')\nexit [int]$env:DOCKER_ANSWER\n",
  '.env': 'INVENTED=demo\n',
  '.env.test': 'INVENTED=test\n',
  'private/links.test.json': '[]',
  'private/addresses.test.json': '[]',
  'backups/saved.json': '{}',
};

/** Runs one script in a new project. Gives what it printed, the Docker calls and the files it left. */
function run(script, options = [], answer = 0) {
  const folder = mkdtempSync(join(tmpdir(), 'fairshare-scripts-'));
  try {
    for (const [name, content] of Object.entries(FILES)) {
      mkdirSync(join(folder, name, '..'), { recursive: true });
      writeFileSync(join(folder, name), content);
    }
    mkdirSync(join(folder, 'scripts'));
    for (const name of [...SCRIPTS, 'common.ps1']) copyFileSync(join(ROOT, 'scripts', name), join(folder, 'scripts', name));
    const record = join(folder, 'calls');
    const { PATH, Path, ...rest } = process.env;
    const { status, stdout, stderr } = spawnSync(
      PWSH,
      ['-NoProfile', '-NonInteractive', '-File', join(folder, 'scripts', script), ...(EXTRA[script] ?? []), ...options],
      {
        cwd: folder,
        encoding: 'utf8',
        env: { ...rest, PATH: join(folder, 'stand-in'), DOCKER_CALLS: record, DOCKER_ANSWER: String(answer), NO_COLOR: '1' },
      },
    );
    return {
      status,
      text: stdout + stderr,
      calls: existsSync(record) ? readFileSync(record, 'utf8').trim().split(/\r?\n/) : [],
      settings: { demo: readFileSync(join(folder, '.env'), 'utf8'), test: readFileSync(join(folder, '.env.test'), 'utf8') },
    };
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

test('the six scripts are found', () => {
  assert.deepEqual(SCRIPTS, ['backup.ps1', 'google-signin.ps1', 'load.ps1', 'restore.ps1', 'setup.ps1', 'start.ps1']);
});

for (const script of SCRIPTS) {
  test(`BR16.1 ${script} refuses the demo before anything happens`, () => {
    for (const copy of ['demo', 'DEMO']) {
      const { status, text, calls, settings } = run(script, ['-Copy', copy]);
      assert.notEqual(status, 0);
      assert.ok(text.replace(/\s*\r?\n[\s|]*/g, ' ').includes(REFUSED), text);
      assert.deepEqual(calls, []);
      assert.deepEqual(settings, { demo: FILES['.env'], test: FILES['.env.test'] });
    }
  });

  test(`BR16.1 ${script} works with the new test copy when no copy is named`, () => {
    const { status, text, calls, settings } = run(script);
    assert.equal(status, 0, text);
    assert.equal(settings.demo, FILES['.env']);
    if (script === 'setup.ps1') {
      assert.deepEqual(calls, []);
      assert.match(settings.test, /^FAIRSHARE_PORT=8041$/m);
      assert.match(settings.test, /^FAIRSHARE_NOCODB_PORT=18091$/m);
      assert.match(settings.test, /^FAIRSHARE_ADDRESSES_FILE=\/private\/addresses\.test\.json$/m);
      return;
    }
    assert.ok(calls.length > 0);
    for (const call of calls) assert.match(call, /^compose --project-name fairshare-full-test --env-file \.env\.test (?!-)/);
  });
}

test('a restore that failed leaves the service stopped', () => {
  const { status, calls } = run('restore.ps1', [], 1);
  assert.notEqual(status, 0);
  assert.ok(calls.every((call) => !call.includes(' up ')));
});

test('BR16.1 the compose files use no name and no port of a copy that already exists', () => {
  const names = [];
  for (const file of ['compose.yaml', 'compose.test.yaml']) {
    const text = read(file);
    names.push(/^name: (\S+)$/m.exec(text)[1]);
    names.push(...[...text.matchAll(/^ +image: (fairshare\S*)$/gm)].map(([, image]) => image));
    assert.doesNotMatch(text, /8040|18090/, file);
  }
  assert.deepEqual([...new Set(names)].sort(), [
    'fairshare-full-checks', 'fairshare-full-checks:local', 'fairshare-full-test', 'fairshare-full:local',
  ]);
});

test('BR16.1 no script names a project of the demo or of the first release', () => {
  for (const script of [...SCRIPTS, 'common.ps1']) {
    assert.doesNotMatch(read(`scripts/${script}`), /fairshare-2|'fairshare'|'fairshare-test'|= '\.env'/, script);
  }
});
