// The finished files themselves: up to date, complete, and without anything private.
import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import { test } from 'node:test';
import { build, SETS } from '../../build.mjs';
import { readFlow } from './run-flow.mjs';

const all = Object.keys(build()).map((file) => {
  const [, set, name] = file.replace('.json', '').split('/');
  return [`${set}/${name}`, readFlow(set, name)];
});

test('the finished files are the ones that the source gives', () => {
  const built = build();
  for (const [name, flow] of all) assert.deepEqual(flow, JSON.parse(built[`ready/${name}.json`]), name);
  for (const set of Object.keys(SETS)) {
    const files = readdirSync(new URL(`../../ready/${set}/`, import.meta.url)).map((file) => `ready/${set}/${file}`);
    assert.deepEqual(files.filter((file) => !(file in built)), [], 'left over');
    for (const name of ['messages', 'deliver', 'timer', 'health']) assert.ok(files.includes(`ready/${set}/${name}.json`));
  }
});

test('NFR4 no file holds a credential, a number of an account or a number of n8n', () => {
  for (const [name, flow] of all) {
    const text = JSON.stringify(flow);
    for (const key of ['credentials', 'webhookId', 'pinData', 'staticData', 'instanceId', 'versionId', 'meta']) {
      assert.ok(!text.includes(`"${key}"`), `${name} has ${key}`);
    }
    assert.ok(!('id' in flow) && flow.nodes.every((node) => !('id' in node)), name);
    assert.doesNotMatch(text, /\d{6,}/, name); // no Telegram number
    assert.doesNotMatch(text, /X-FairShare-Secret|\d+:[A-Za-z0-9_-]{30,}|AIza/i, name);
    assert.ok(!text.includes('committeeHeadChat","value"') || text.includes('FILL_IN_AFTER_IMPORT'), name);
  }
});

test('NFR5 BR11.8 n8n keeps nothing of a run', () => {
  for (const [name, { settings, active }] of all) {
    assert.deepEqual(settings, {
      executionOrder: 'v1', saveDataErrorExecution: 'none', saveDataSuccessExecution: 'none',
      saveManualExecutions: false, saveExecutionProgress: false,
    }, name);
    assert.equal(active, false);
  }
});

test('every connection leads to a step, and every step is reached', () => {
  for (const [name, flow] of all) {
    const names = flow.nodes.map((node) => node.name);
    assert.equal(new Set(names).size, names.length);
    const reached = Object.values(flow.connections).flatMap(({ main }) => main.flat().map((to) => to.node));
    assert.deepEqual(reached.filter((to) => !names.includes(to)), [], name);
    assert.deepEqual(names.slice(1).filter((step) => !reached.includes(step)), [], name);
    for (const node of flow.nodes) {
      assert.ok(node.type && node.typeVersion && node.position.length === 2 && node.parameters, `${name} ${node.name}`);
      if (node.parameters.jsCode) new Function(node.parameters.jsCode); // the code can be read
    }
  }
});

test('NFR1 BR11.1 every call to the service uses the secret of n8n', () => {
  for (const [name, flow] of all) {
    for (const { parameters } of flow.nodes.filter((node) => node.type.endsWith('.httpRequest'))) {
      assert.equal(parameters.genericAuthType, 'httpHeaderAuth', name);
      assert.match(parameters.url, /^=\{\{ \$\('Settings'\)\.first\(\)\.json\.serviceUrl \}\}\//);
    }
  }
});

test('BR11.9 the demo set and the test set use different services', () => {
  assert.notEqual(SETS.demo.serviceUrl, SETS.test.serviceUrl);
});
