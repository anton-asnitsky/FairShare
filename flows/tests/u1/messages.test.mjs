// The flow "Messages": what arrives from Telegram, emergencies, and texts that could not be saved.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFlow, runFlow } from './run-flow.mjs';

const flow = readFlow('demo', 'messages');
const DATE = 1798452000; // 2026-12-28
const LONG = `fire ${'😀'.repeat(2045)}`;

const privately = (content, chat = { id: 11, type: 'private' }) => ({
  update_id: 7, message: { message_id: 1, date: DATE, from: { id: 11 }, chat, ...content },
});
const press = (data, chat = { id: 11, type: 'private' }) => ({
  update_id: 8, callback_query: { id: 'cb', from: { id: 11 }, data, message: { chat } },
});
// Saving an emergency works here; its failures are tested in tests/u2.
const answering = (answers) => (path) => {
  const answer = { '/emergency': { result: 'done' }, ...answers }[path];
  if (answer instanceof Error) throw answer;
  return Array.isArray(answer) ? answer.shift() : answer;
};
const run = (update, answers = {}, telegram) => runFlow(flow, update, { service: answering(answers), telegram });
const SAVED = { '/submit': { result: 'more_work' }, '/continue': { result: 'done' } };
const isEmergency = (text) => run(privately({ text }), SAVED).steps[0] === 'Safety message';

test('BR11.2 a text is saved first, then read, then waiting messages are sent', () => {
  const seen = run(privately({ text: 'The roof is leaking' }), SAVED);
  assert.deepEqual(seen.steps, ['/submit', '/continue', 'Deliver']);
  assert.deepEqual(seen.calls[0], {
    path: '/submit', method: 'POST', timeout: 8000,
    body: {
      messageKey: 'tg-7', kind: 'text', account: '11', receivedAt: '2026-12-28T10:00:00.000Z', text: 'The roof is leaking',
    },
  });
  assert.deepEqual(seen.calls[1].body, { messageKey: 'tg-7' });
});

test('E1 a button press is answered at once and sent with its value', () => {
  const seen = run(press('approve:1:1'), { '/submit': { result: 'done' } });
  assert.deepEqual(seen.steps, ['Answer button', '/submit', 'Deliver']);
  const { receivedAt, ...body } = seen.calls[0].body;
  assert.deepEqual(body, { messageKey: 'tg-8', kind: 'button', account: '11', button: 'approve:1:1' });
  assert.ok(Math.abs(Date.now() - Date.parse(receivedAt)) < 5000);
});

test('E1 every answer of the service has its way', () => {
  for (const result of ['done', 'ignored', 'refused']) {
    assert.deepEqual(run(privately({ text: 'x' }), { '/submit': { result } }).steps, ['/submit', 'Deliver']);
  }
  const slow = run(privately({ text: 'x' }), { ...SAVED, '/continue': new Error('timeout') });
  assert.deepEqual(slow.steps, ['/submit', '/continue', 'Deliver']); // no outage: the text is saved
});

test('BR3.2 BR4.8 groups, photos, stickers and edits are ignored', () => {
  const ignored = [
    privately({ text: 'I smell gas' }, { id: -5, type: 'group' }),
    privately({ text: 'The roof is leaking' }, { id: -5, type: 'supergroup' }),
    press('approve:1:1', { id: -5, type: 'group' }),
    { update_id: 9, callback_query: { id: 'cb', from: { id: 11 }, data: 'approve:1:1' } },
    privately({ photo: [{}] }),
    privately({ photo: [{}], caption: 'The roof is leaking' }),
    privately({ sticker: {} }),
    { update_id: 9, edited_message: { text: 'I smell gas', chat: { type: 'private' } } },
  ];
  for (const update of ignored) assert.deepEqual(run(update, SAVED).steps, []);
  assert.deepEqual(flow.nodes[0].parameters.updates, ['message', 'callback_query']);
});

test('BR5.2 the fixed list decides what is an emergency', () => {
  const emergencies = [
    'I smell gas', 'GAS!', 'There is a fire', 'smoke in the stairwell', 'sparks from the socket', 'it is sparking',
    'we are stuck in the lift', 'Trapped   in\nthe lift', 'stuck-in-the-elevator', 'trapped in the elevator',
    'the fire extinguisher is gone and there is a fire', 'the gas bill came and I smell gas', 'ＧＡＳ',
  ];
  const normal = [
    'the fire extinguisher is empty', 'The Fire-Door is broken', 'smoke detector beeps', 'my gas bill is high',
    'the gasket is broken', 'firewall', 'smokers in the lobby', 'the lift is stuck', 'a gas  bill and a fire door',
  ];
  for (const text of emergencies) assert.ok(isEmergency(text), text);
  for (const text of normal) assert.ok(!isEmergency(text), text);
});

test('BR5.2 taking out a harmless phrase never makes a new emergency', () => {
  assert.ok(!isEmergency('stuck in fire door the lift'));
});

test('AC13 BR5.1 BR5.3 BR5.4 an emergency gives the safety message first, then the alert', () => {
  const seen = run(privately({ text: 'I smell gas <now>' }), { '/sender': { signedIn: true, apartment: 4 } });
  assert.deepEqual(seen.steps, ['Safety message', '/sender', 'Alert', '/emergency']); // never sent on as a report or a price
  const [safety, alert] = seen.sent;
  assert.equal(safety.chat, '11');
  assert.match(safety.text, /^To the sender\n.*call the emergency services/s);
  assert.equal(alert.chat, 'head-chat');
  assert.match(alert.text, /^To the committee head\n.*No case is open yet.*From: apartment 4\n\nI smell gas &lt;now&gt;$/s);
  assert.equal(seen.calls[0].timeout, 3000);
});

test('BR5.1 a photo caption is checked too', () => {
  const update = privately({ photo: [{}], caption: 'Smoke here' });
  assert.deepEqual(run(update).steps, ['Safety message', '/sender', 'Alert', '/emergency']);
});

test('BR5.4 the alert goes out whatever the service says', () => {
  const alert = (answer) => run(privately({ text: 'fire' }), { '/sender': answer }).sent[1].text;
  assert.match(alert({ signedIn: false, apartment: null }), /From: not signed in/);
  for (const answer of [new Error('timeout'), { error: 'refused' }, {}]) {
    assert.match(alert(answer), /From: sender not checked/);
  }
});

test('BR5.4 a very long emergency text continues in a second alert', () => {
  const alerts = run(privately({ text: LONG }), {}).sent.slice(1);
  assert.equal(alerts.length, 2);
  assert.ok(alerts.every((alert) => alert.text.length <= 4096 && alert.text.startsWith('To the committee head\n')));
  assert.equal(alerts.map((alert) => alert.text).join('').match(/😀/gu).length, 2045);
});

test('BR5.4 each part of a long alert is tried again on its own, and none is sent twice', () => {
  for (const failing of ['EMERGENCY MESSAGE', 'continued:']) {
    let tries = 0;
    const seen = run(privately({ text: LONG }), {}, ({ text }) => {
      if (text.includes(failing) && (tries += 1) < 3) throw new Error('offline');
    });
    assert.equal(tries, 3, failing);
    assert.deepEqual(seen.steps, ['Safety message', '/sender', 'Alert', 'Second alert', '/emergency'], failing);
  }
});

test('BR5.4 the second part goes out before the failure of the first is logged', () => {
  const seen = run(privately({ text: LONG }), {}, ({ text }) => {
    if (text.includes('EMERGENCY MESSAGE')) throw new Error('offline');
  });
  assert.deepEqual(seen.steps, ['Safety message', '/sender', 'Second alert', '/emergency', 'Write log']);
  assert.deepEqual(seen.log.map((line) => line.step), ['emergency alert']);
});

test('BR5.4 even a text full of links loses nothing in the alert', () => {
  const text = `fire ${'a./'.repeat(1363)}`;
  const alerts = run(privately({ text }), {}).sent.slice(1);
  assert.ok(alerts.length === 2 && alerts.every((alert) => alert.text.length <= 4096));
  assert.equal(alerts.map((alert) => alert.text).join('').match(/\//g).length, 1363);
});

const TRICKY = 'see http://evil.example/x or a@b.example, /start @someone #tag 3.5';
const CLICKABLE = ['http://', 'evil.example', 'a@b', '/start', '@someone', '#tag'];

test('BR4.10 the alert has no link, command or name to click on', () => {
  const { text } = run(privately({ text: `gas ${TRICKY}` }), {}).sent[1];
  assert.deepEqual(CLICKABLE.filter((part) => text.includes(part)), []);
  assert.ok(text.replaceAll('\u200b', '').endsWith(`gas ${TRICKY}`));
});

test('BR4.10 the "not saved" notice has no link, command or name to click on', () => {
  const { text } = run(privately({ text: TRICKY }), { '/submit': {} }).sent[0];
  assert.deepEqual(CLICKABLE.filter((part) => text.includes(part)), []);
  assert.ok(text.replaceAll('\u200b', '').endsWith('see http://evil.example/x or [address hidden] /start @someone #tag 3.5'));
});

test('BR11.6 a long text that was not saved goes out in two parts, each tried on its own', () => {
  let tries = 0;
  const seen = run(privately({ text: LONG.replace('fire', 'leak') }), { '/submit': {} }, ({ text }) => {
    if (text.includes('continued:') && (tries += 1) < 3) throw new Error('offline');
  });
  assert.deepEqual(seen.steps, [
    '/submit', '/submit', 'Not saved message', 'Second not saved message', 'Deliver', 'Write log',
  ]);
});

test('BR11.6 a text that grows too much is shortened and marked, and still fits', () => {
  const { sent } = run(privately({ text: 'a@b '.repeat(1024) }), { '/submit': {} });
  assert.equal(sent.length, 2);
  assert.ok(sent.every(({ text }) => text.length <= 4096) && sent[1].text.endsWith(' ... (shortened)'));
});

test('BR11.8 waiting messages that could not be sent are logged', () => {
  const deliver = () => { throw new Error('Workflow is not active'); };
  const seen = runFlow(flow, privately({ text: 'x' }), { service: answering(SAVED), deliver });
  assert.deepEqual(seen.steps, ['/submit', '/continue', 'Deliver', 'Write log']);
  assert.deepEqual(seen.log.map(({ step, reason }) => [step, reason]), [['delivery', 'waiting messages could not be sent']]);
});

test('BR5.5 every emergency message gets its own alert', () => {
  const twice = [1, 2].map(() => run(privately({ text: 'fire' })).sent.length);
  assert.deepEqual(twice, [2, 2]);
});

test('BR5.3 a safety message that fails is tried again, logged, and does not stop the alert', () => {
  let tries = 0;
  const seen = run(privately({ text: 'fire' }), {}, ({ chat }) => {
    if (chat === '11') { tries += 1; throw new Error('Bad Request: secret details'); }
  });
  assert.equal(tries, 3);
  assert.deepEqual(seen.sent.map((message) => message.chat), ['head-chat']);
  assert.deepEqual(seen.log.map(({ step, reason }) => [step, reason]), [
    ['safety message', 'Telegram did not accept the message'],
  ]);
});

test('BR11.6 one more try with the same key', () => {
  for (const first of [new Error('timeout'), { result: 'not_saved' }, { error: 'failed' }, 'odd', {}]) {
    let count = 0;
    const service = (path) => {
      if (path !== '/submit') return {};
      count += 1;
      if (count > 1) return { result: 'done' };
      if (first instanceof Error) throw first;
      return first;
    };
    const seen = runFlow(flow, privately({ text: 'x' }), { service });
    assert.deepEqual(seen.steps, ['/submit', '/submit', 'Deliver']);
    assert.deepEqual(seen.calls[0], seen.calls[1]);
  }
});

test('BR11.6 a text that was not saved goes to the committee head, without numbers and addresses', () => {
  const text = 'Leak <b>!</b> Call 050-123 4567 or 1234567 or me@mail.example, apartment 12, price 4400';
  const seen = run(privately({ text }), { '/submit': { result: 'not_saved' } });
  assert.deepEqual(seen.steps, ['/submit', '/submit', 'Not saved message', 'Deliver', 'Write log']);
  const [message] = seen.sent;
  assert.equal(message.chat, 'head-chat');
  assert.match(message.text, /^To the committee head\nSender not checked, not saved\./);
  assert.match(message.text, /Leak &lt;b&gt;!&lt;\/\u200bb&gt; Call \[number hidden\] or \[number hidden\] or \[address hidden\]/);
  assert.match(message.text, /apartment 12, price 4400$/);
  assert.deepEqual(seen.log.map((line) => line.step), ['save message']);
  assert.ok(!JSON.stringify(seen.log).includes('Leak'));
});

test('BR11.6 a press that was not done says so', () => {
  const seen = run(press('approve:1:1'), { '/submit': new Error('timeout') });
  assert.equal(seen.sent.at(-1).text, 'To the committee head\nFairShare could not confirm this press. Look at the newest message about the case, then press again if it is still needed.');
});

test('BR11.6 without Telegram the failure is logged without the text', () => {
  const seen = run(privately({ text: 'My private text' }), { '/submit': {} }, () => { throw new Error('offline'); });
  assert.deepEqual(seen.log.map((line) => line.step).sort(), ['not saved message', 'save message']);
  assert.deepEqual(Object.keys(seen.log[0]), ['loggedAt', 'step', 'reason']);
  assert.ok(!JSON.stringify(seen.log).includes('private'));
});
