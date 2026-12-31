// The guide for changing to the new test copy, and what it may say about the demo (BR16.1, BR16.2).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const guide = readFileSync(new URL('../../docs/running-fairshare.md', import.meta.url), 'utf8').replaceAll('\r', '');
const section = (title) => guide.split(`\n## ${title}\n`)[1].split('\n## ')[0];
const commands = (text) => [...text.matchAll(/^\s*(docker .*|scripts\\.*)$/gm)].map(([, command]) => command.trim());
const inOrder = (text, parts) => {
  let from = 0;
  for (const part of parts) {
    const at = text.indexOf(part, from);
    assert.ok(at >= 0, `missing, or in the wrong place: ${part}`);
    from = at + part.length;
  }
};

test('BR16.1 the guide only stops and starts the demo from this folder', () => {
  const ofTheDemo = [...guide.matchAll(/docker compose [^`\n]*fairshare-2\b[^`\n]*/g)].map(([command]) => command.trim());
  assert.deepEqual(ofTheDemo.sort(), [
    'docker compose --project-name fairshare-2 --env-file .env.test start',
    'docker compose --project-name fairshare-2 --env-file .env.test stop',
  ]);
  assert.ok(!/-Copy demo/i.test(guide));
});

test('BR16.2 the change stops the old copy, backs it up with its own program, and restores into the new one', () => {
  const [change, back] = section('Changing to the new test copy').split('**Going back**');
  inOrder(change, [
    'fairshare-test --env-file .env.test stop service',
    'image: fairshare-service:test-2026-12-30',
    'build: !reset null',
    'pull_policy: never',
    'backup backup /backups/old-test-copy.json',
    '--project-name fairshare-test --env-file .env.test stop\n',
    'scripts\\start.ps1',
    'scripts\\restore.ps1 -File backups\\old-test-copy.json',
    'scripts\\load.ps1',
  ]);
  inOrder(back, ['--project-name fairshare-full-test --env-file .env.test stop', '--project-name fairshare-test --env-file .env.test start']);
});

test('BR16.2 no command for the old copy builds, removes or restarts anything', () => {
  const ofTheOldCopy = commands(section('Changing to the new test copy')).filter((line) => /fairshare-test\b/.test(line));
  assert.ok(ofTheOldCopy.length >= 4);
  for (const line of ofTheOldCopy) assert.doesNotMatch(line, /\s(?:up|down|rm|build|--build|prune|--volumes|restart)(?:\s|$)/, line);
});

test('every command for a copy names its settings file, because Docker would read .env otherwise', () => {
  const ofACopy = [...guide.matchAll(/docker compose --project-name fairshare-[^`\n]*/g)].map(([command]) => command);
  assert.ok(ofACopy.length >= 9);
  assert.deepEqual(ofACopy.filter((command) => !command.includes('--env-file .env.test ')), []);
});

test('every link to a section of the guide leads somewhere', () => {
  const anchors = [...guide.matchAll(/^#+ (.*)$/gm)].map(([, title]) =>
    title.toLowerCase().replace(/[^\w\- ]/g, '').replaceAll(' ', '-'),
  );
  const links = [...guide.matchAll(/\]\(#([^)]+)\)/g)].map(([, link]) => link);
  assert.ok(links.includes('10-ollama-for-the-search-in-the-documents'));
  assert.deepEqual(links.filter((link) => !anchors.includes(link)), []);
});
