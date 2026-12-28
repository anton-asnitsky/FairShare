// The flow "Deliver" in piece 2: 0 to 12 buttons in rows of three, and what happens with more (E5).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFlow, runFlow } from '../u1/run-flow.mjs';

const flow = readFlow('demo', 'deliver');

/** `count` buttons in rows of three, as the service gives them. */
function rowsOf(count) {
  const rows = [];
  for (let i = 0; i < count; i += 1) {
    if (i % 3 === 0) rows.push([]);
    rows.at(-1).push({ label: `Label ${i}`, value: `setapt:12:1:${i}` });
  }
  return rows;
}
/** The service hands out the messages one by one, or all at once; each is given out only once. */
function deliver(messages, atOnce) {
  const waiting = [...messages];
  const results = [];
  const service = (path, body) => {
    if (path === '/collect') return { messages: waiting.splice(0, atOnce ? waiting.length : 1) };
    results.push([body.id, body.outcome]);
    return { result: 'done' };
  };
  return { ...runFlow(flow, {}, { service }), results };
}
const message = (id, count) => ({ id, chat: id, text: `Text ${id}`, buttons: rowsOf(count) });

test('E5 0 to 12 buttons are shown in rows of three, each with its own label and value', () => {
  for (let count = 0; count <= 12; count += 1) {
    const { sent, results } = deliver([message('a', count)]);
    assert.deepEqual(sent[0].buttons, rowsOf(count).map((row) => row.map(({ label, value }) => [label, value])), `${count}`);
    assert.deepEqual(results, [['a', 'delivered']]);
  }
});

test('E5 a message with 13 buttons is not sent but reported, and the next one still goes out', () => {
  for (const atOnce of [false, true]) {
    const { sent, results, stopped } = deliver([message('a', 13), message('b', 12), message('c', 0)], atOnce);
    assert.deepEqual(sent.map(({ chat }) => chat).sort(), ['b', 'c']);
    assert.deepEqual([...results].sort(), [['a', 'retry'], ['b', 'delivered'], ['c', 'delivered']]);
    assert.equal(stopped, null);
  }
});

test('E5 the rows are fixed in the file, and none is empty, because n8n drops an expression', () => {
  const senders = flow.nodes.filter((node) => node.type.endsWith('.telegram'));
  assert.equal(senders.length, 13);
  const sizes = senders.map(({ parameters }) => parameters.inlineKeyboard?.rows.map(({ row }) => row.buttons.length) ?? []);
  assert.deepEqual(sizes, [
    [], [1], [2], [3], [3, 1], [3, 2], [3, 3], [3, 3, 1], [3, 3, 2], [3, 3, 3], [3, 3, 3, 1], [3, 3, 3, 2], [3, 3, 3, 3],
  ]);
});

test('E5 the extra output of the switch comes last and leads to the report', () => {
  const { parameters } = flow.nodes.find((node) => node.name === 'Buttons');
  assert.equal(parameters.options.fallbackOutput, 'extra');
  const { main } = flow.connections.Buttons;
  assert.equal(main.length, parameters.rules.values.length + 1);
  assert.deepEqual(main.at(-1).map((to) => to.node), ['Delivery result']);
});
