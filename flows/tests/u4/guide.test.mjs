// The version of part 1 stays available (BR20.2, NFR33). Installing part 2 is done by hand, so this
// checks the order of the steps in the guide. The scripts build the program, so part 1 has to be kept first.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const guide = readFileSync(new URL('../../../docs/running-fairshare.md', import.meta.url), 'utf8');
const section = guide.slice(guide.indexOf('## Installing part 2'), guide.indexOf('## The experiment'));

test('BR20.2 part 1 is kept and backed up with its own program before part 2 is built', () => {
  const steps = [
    'image tag fairshare-full:local fairshare-full:part-1',
    'record_store.backup backup',
    'scripts\\start.ps1\n',
    '**Going back.**',
    'FAIRSHARE_FIRST_CASE_NUMBER=', // before a case number can come back
    'record_store.backup restore',
  ];
  const places = steps.map((words) => section.replaceAll('\r\n', '\n').indexOf(words));
  assert.ok(places.every((place) => place > 0), String(places));
  assert.deepEqual(places, [...places].sort((a, b) => a - b));
});

test('BR20.2 no command of these steps deletes data or touches the demo', () => {
  const commands = [...section.matchAll(/```powershell\r?\n(.*?)```/gs)].map(([, lines]) => lines).join('\n');
  assert.ok(commands.includes('docker compose'));
  assert.ok(!/\bdown\b|--volumes|prune|\brm (?!--no-deps)|fairshare-2|fairshare-service/.test(commands.replaceAll('run --rm', 'run')));
  for (const line of commands.split('\n').filter((each) => each.includes('part-1.yaml'))) assert.ok(!/--build\b/.test(line));
});
