// The flow "Problem", which can be left out: delete this file together with flows/src/problem.mjs.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFlow, runFlow } from './run-flow.mjs';

// What n8n gives to an error flow. Nothing of it may be passed on.
const FAILURE = {
  execution: { id: '1', error: { message: 'I smell gas', stack: 'secret' }, lastNodeExecuted: 'Sort message' },
  workflow: { id: '2', name: 'private name' },
};

test('BR11.8 a flow that stopped gives one fixed message to the committee head, without details', () => {
  const { sent } = runFlow(readFlow('demo', 'problem'), FAILURE);
  assert.equal(sent.length, 1);
  assert.equal(sent[0].chat, 'head-chat');
  assert.match(sent[0].text, /^To the committee head\n/);
  assert.doesNotMatch(sent[0].text, /gas|secret|private name|Sort message/);
});

test('it needs no code node and no service, because these may be what failed', () => {
  for (const set of ['demo', 'test']) {
    const types = readFlow(set, 'problem').nodes.map((node) => node.type.replace('n8n-nodes-base.', ''));
    assert.deepEqual(types, ['errorTrigger', 'set', 'telegram']);
  }
});

test('the message is tried three times', () => {
  let tries = 0;
  runFlow(readFlow('demo', 'problem'), FAILURE, { telegram: () => { tries += 1; throw new Error('offline'); } });
  assert.equal(tries, 3);
});
