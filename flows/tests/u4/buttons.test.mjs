// Notices, closing messages and the reminder through the finished n8n files, which U4 does not change (step 15).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFlow, runFlow } from '../u1/run-flow.mjs';

const messages = readFlow('demo', 'messages');
const DATE = 1798452000; // 2026-12-28
const chat = { id: 11, type: 'private' };
const text = (content) => ({ update_id: 7, message: { message_id: 1, date: DATE, from: { id: 11 }, chat, text: content } });
const press = (data) => ({
  update_id: 8,
  callback_query: { id: 'cb', from: { id: 11 }, data, message: { chat, date: DATE, text: 'Case 1: draft, not sent.' } },
});
const answers = { '/submit': { result: 'done' }, '/continue': { result: 'done' }, '/emergency': { result: 'done' } };
const run = (update, changes = {}) => runFlow(messages, update, { service: (path) => ({ ...answers, ...changes })[path] });

const deliver = (message) => {
  const waiting = [message];
  const outcomes = [];
  const service = (path, body) => {
    if (path === '/collect') return { messages: waiting.splice(0, 1) };
    outcomes.push(body.outcome);
    return { result: 'done' };
  };
  const { sent } = runFlow(readFlow('demo', 'deliver'), {}, { service });
  assert.deepEqual(outcomes, ['delivered']);
  assert.equal(sent.length, 1);
  return sent[0];
};

test('BR17.8 the preview goes out with Send, Write my own and Discard', () => {
  const buttons = [[
    { label: 'Send', value: 'sendnotice:1234567:12' },
    { label: 'Write my own', value: 'ownnotice:1234567:12' },
    { label: 'Discard', value: 'dropnotice:1234567:12' },
  ]];
  const sent = deliver({ id: 'noticePreview:1:1', chat: '11', text: 'Case 1: draft, not sent.', buttons });
  assert.deepEqual(sent.buttons, [buttons[0].map(({ label, value }) => [label, value])]);
  for (const { value } of buttons[0]) assert.ok(Buffer.byteLength(value) <= 64); // the limit of Telegram
});

test('BR19.5 the reminder goes out with all of its ten buttons', () => {
  const button = (n) => ({ label: `Notice: case ${n}`, value: `notice:${n}` });
  const buttons = [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10]].map((row) => row.map(button));
  const sent = deliver({ id: 'reminder:2026-12-28', chat: '11', text: 'Good morning.', buttons });
  assert.deepEqual(sent.buttons.flat().map(([, value]) => value), buttons.flat().map(({ value }) => value));
});

test('BR17.12 BR18.2 a notice and a closing message go out without buttons, and no sign of them is formatting', () => {
  for (const content of ['Notice from the building committee\n<b>Water</b> *off* _today_', 'Case 1 is closed: roof, leak.']) {
    const sent = deliver({ id: 'x', chat: '11', text: `To the resident\n${content}`, buttons: [] });
    // The flow sends HTML, so what Telegram shows is the text with these three signs put back.
    const shown = sent.text.replaceAll('&lt;', '<').replaceAll('&gt;', '>').replaceAll('&amp;', '&');
    assert.equal(shown, `To the resident\n${content}`);
    assert.ok(!sent.text.includes('<b>'));
    assert.ok(!sent.buttons?.length);
  }
});

test('BR17.7 "Draft a notice" is answered at once, saved, and continued', () => {
  const seen = run(press('notice:1'), { '/submit': { result: 'more_work' } });
  assert.deepEqual(seen.steps, ['Answer button', '/submit', '/continue', 'Deliver']);
  const { receivedAt, ...body } = seen.calls[0].body;
  assert.deepEqual(body, { messageKey: 'tg-8', kind: 'button', account: '11', button: 'notice:1' });
  assert.ok(receivedAt);
});

test('BR17.9 BR17.11 BR17.17 the other three buttons are done in one call', () => {
  for (const action of ['sendnotice', 'ownnotice', 'dropnotice']) {
    const seen = run(press(`${action}:1:2`));
    assert.deepEqual(seen.steps, ['Answer button', '/submit', 'Deliver']);
    assert.equal(seen.calls[0].body.button, `${action}:1:2`);
  }
});

test('BR17.9 BR17.14 an own notice reaches the service whole, at its longest too', () => {
  const longest = `First line\n${'x'.repeat(2989)}`;
  const seen = run(text(longest));
  assert.deepEqual(seen.steps, ['/submit', 'Deliver']);
  assert.equal(seen.calls[0].body.text, longest);
});

test('AC41 BR17.16 an own notice with an emergency word is an emergency and reaches the service whole', () => {
  const own = `The gas is off on Tuesday.\n${'x'.repeat(2900)}`;
  const seen = run(text(own));
  assert.equal(seen.steps[0], 'Safety message');
  assert.ok(!seen.steps.includes('/submit') && !seen.steps.includes('/continue'));
  const calls = seen.calls.filter(({ path }) => path === '/emergency');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].body.text, own);
  assert.equal(calls[0].body.messageKey, 'tg-7');
});

test('BR17.16 when the answer is lost, the emergency is sent again with the same key', () => {
  let tries = 0;
  const service = (path) => {
    if (path === '/emergency' && (tries += 1) === 1) throw new Error('no answer');
    return answers[path];
  };
  const { calls } = runFlow(messages, text('The gas is off on Tuesday.'), { service });
  const keys = calls.filter(({ path }) => path === '/emergency').map(({ body }) => body.messageKey);
  assert.ok(tries >= 2);
  assert.deepEqual([...new Set(keys)], ['tg-7']);
});
