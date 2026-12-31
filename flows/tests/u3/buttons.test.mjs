// Questions through the finished n8n files of the first release, which U3 does not change (step 14).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFlow, runFlow } from '../u1/run-flow.mjs';

const messages = readFlow('demo', 'messages');
const DATE = 1798452000; // 2026-12-28
const chat = { id: 11, type: 'private' };
const text = (content) => ({ update_id: 7, message: { message_id: 1, date: DATE, from: { id: 11 }, chat, text: content } });
const press = (data) => ({
  update_id: 8,
  callback_query: { id: 'cb', from: { id: 11 }, data, message: { chat, date: DATE, text: 'Is this a question or a fault report?' } },
});
const answers = { '/submit': { result: 'more_work' }, '/continue': { result: 'done' }, '/emergency': { result: 'done' } };
const run = (update, changes = {}) => runFlow(messages, update, { service: (path) => ({ ...answers, ...changes })[path] });

test('BR12.5 the message with Question and Fault goes out with its two buttons in one row', () => {
  const value = (action) => `${action}:tg-123456789012345`;
  const waiting = [{
    id: 'chooseKind:tg-123456789012345', chat: '11', text: 'Is this a question or a fault report?',
    buttons: [[{ label: 'Question', value: value('question') }, { label: 'Fault', value: value('fault') }]],
  }];
  const outcomes = [];
  const service = (path, body) => {
    if (path === '/collect') return { messages: waiting.splice(0, 1) };
    outcomes.push(body.outcome);
    return { result: 'done' };
  };
  const { sent } = runFlow(readFlow('demo', 'deliver'), {}, { service });
  assert.deepEqual(sent.map(({ buttons }) => buttons), [[[['Question', value('question')], ['Fault', value('fault')]]]]);
  assert.deepEqual(outcomes, ['delivered']);
  assert.ok(value('question').length <= 64); // the limit of Telegram, in bytes
});

test('BR12.6 a press of a resident is answered, saved, and continued like a text', () => {
  for (const action of ['question', 'fault']) {
    const seen = run(press(`${action}:tg-7`));
    assert.deepEqual(seen.steps, ['Answer button', '/submit', '/continue', 'Deliver']);
    const { receivedAt, ...body } = seen.calls[0].body;
    assert.deepEqual(body, { messageKey: 'tg-8', kind: 'button', account: '11', button: `${action}:tg-7` });
    assert.ok(receivedAt);
  }
  assert.deepEqual(run(press('fault:tg-7'), { '/submit': { result: 'refused' } }).steps, ['Answer button', '/submit', 'Deliver']);
});

test('BR12.1 a question is sent to the service as any other text', () => {
  const seen = run(text('Who pays for the parking gate?'));
  assert.deepEqual(seen.steps, ['/submit', '/continue', 'Deliver']);
  assert.equal(seen.calls[0].body.text, 'Who pays for the parking gate?');
});

test('AC22 BR12.1 a question with an emergency word is an emergency and never reaches the questions', () => {
  const seen = run(text('Is there gas? Who pays?'));
  assert.equal(seen.steps[0], 'Safety message');
  assert.ok(!seen.steps.includes('/submit') && !seen.steps.includes('/continue'));
  assert.ok(seen.steps.includes('/emergency'));
});
