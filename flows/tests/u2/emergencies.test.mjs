// The flow "Messages" in piece 2: the alert with its button, saving an emergency, and "Open a case".
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { readFlow, runFlow } from '../u1/run-flow.mjs';

const flow = readFlow('demo', 'messages');
const DATE = 1798452000; // 2026-12-28
const { samples, unreadable } = JSON.parse(readFileSync(new URL('./alert-samples.json', import.meta.url), 'utf8'));

/** A text of the samples: a string, or a list of pieces. */
const joined = (text) =>
  typeof text === 'string' ? text : text.map((piece) => (typeof piece === 'string' ? piece : piece[0].repeat(piece[1]))).join('');
/** What Telegram shows, and gives back with a press. */
const shown = (html) => html.replaceAll('&lt;', '<').replaceAll('&gt;', '>').replaceAll('&amp;', '&');

const privately = (content, update_id = 7) => ({
  update_id, message: { message_id: 1, date: DATE, from: { id: 22 }, chat: { id: 22, type: 'private' }, ...content },
});
const press = (data, message) => ({
  update_id: 8, callback_query: { id: 'cb', from: { id: 11 }, data, message: { chat: { id: 11, type: 'private' }, ...message } },
});
/** Answers of the service by path; a list is used up one by one. */
const run = (update, answers = {}, telegram) => {
  const service = (path) => {
    const answer = Array.isArray(answers[path]) ? answers[path].shift() : answers[path];
    if (answer instanceof Error) throw answer;
    return answer;
  };
  return runFlow(flow, update, { service, telegram });
};
const DONE = { '/emergency': { result: 'done' } };
const saves = (seen) => seen.calls.filter(({ path }) => path === '/emergency');
const LONG = `gas ${'x'.repeat(4000)}`;

test('AC13 BR5.6 FR5.6 the order is safety message, alert, saving', () => {
  const seen = run(privately({ text: 'I smell gas, me@mail.example' }), DONE);
  assert.deepEqual(seen.steps, ['Safety message', '/sender', 'Alert', '/emergency']);
  const { alertedAt, ...body } = seen.calls[1].body;
  assert.deepEqual(body, {
    messageKey: 'tg-7', account: '22', receivedAt: '2026-12-28T10:00:00.000Z', text: 'I smell gas, me@mail.example',
  });
  assert.ok(Math.abs(Date.now() - Date.parse(alertedAt)) < 5000);
  assert.equal(seen.calls[1].timeout, 8000);
  assert.deepEqual(seen.log, []);
});

test('BR5.6 a long emergency is saved once, with its full text, after both parts of the alert', () => {
  const seen = run(privately({ text: LONG }), DONE);
  assert.deepEqual(seen.steps, ['Safety message', '/sender', 'Alert', 'Second alert', '/emergency']);
  assert.equal(saves(seen)[0].body.text, LONG);
});

test('BR5.6 one more try with the same key, and no notice if it works', () => {
  for (const first of [new Error('timeout'), { result: 'not_saved' }, { error: 'failed' }, {}, 'odd']) {
    const seen = run(privately({ text: 'fire' }), { '/emergency': [first, { result: 'done' }] });
    assert.deepEqual(seen.steps, ['Safety message', '/sender', 'Alert', '/emergency', '/emergency']);
    assert.deepEqual(saves(seen)[0], saves(seen)[1]);
  }
});

test('BR5.6 NFR10 after two failures there is one notice and one line in the log', () => {
  const seen = run(privately({ text: 'fire' }), { '/emergency': new Error('timeout') });
  assert.deepEqual(seen.steps, [
    'Safety message', '/sender', 'Alert', '/emergency', '/emergency', 'Emergency notice', 'Write log',
  ]);
  assert.equal(seen.sent[2].chat, 'head-chat');
  assert.match(seen.sent[2].text, /^To the committee head\n.*not saved yet\. The button "Open a case" still works\.$/);
  assert.deepEqual(seen.log.map(({ step, reason }) => [step, reason]), [
    ['save emergency', 'the service did not confirm it twice'],
  ]);
});

test('BR5.6 the notice names no button if the alert was never sent', () => {
  let failed = false;
  const seen = run(privately({ text: 'fire' }), { '/emergency': new Error('timeout') }, ({ text }) => {
    if (text.includes('EMERGENCY MESSAGE')) { failed = true; throw new Error('offline'); }
  });
  assert.ok(failed);
  const notice = seen.sent.at(-1);
  assert.equal(notice.chat, 'head-chat');
  assert.match(notice.text, /^To the committee head\nAn emergency message arrived, .*not saved\. .*report the fault yourself\.$/);
  assert.ok(!notice.text.includes('button'));
});

test('BR5.6 an emergency is saved without the time of the alert when the alert failed', () => {
  for (const text of ['fire', LONG]) {
    const seen = run(privately({ text }), DONE, ({ text: sent }) => {
      if (sent.includes('EMERGENCY MESSAGE')) throw new Error('offline');
    });
    assert.equal(saves(seen).length, 1);
    assert.ok(!('alertedAt' in saves(seen)[0].body));
    assert.deepEqual(seen.log.map((line) => line.step), ['emergency alert']);
  }
});

test('BR5.6 when only the second part failed, the time of the alert stays, and it is saved', () => {
  const seen = run(privately({ text: LONG }), DONE, ({ text }) => {
    if (text.includes('continued:')) throw new Error('offline');
  });
  assert.deepEqual(seen.steps, ['Safety message', '/sender', 'Alert', '/emergency', 'Write log']);
  assert.ok(saves(seen)[0].body.alertedAt);
});

test('BR5.6 without Telegram the emergency is still saved, and a lost notice is logged', () => {
  const offline = () => { throw new Error('offline'); };
  assert.equal(saves(run(privately({ text: 'fire' }), DONE, offline)).length, 1);
  const { log } = run(privately({ text: 'fire' }), {}, offline);
  assert.deepEqual(log.map((line) => line.step).sort(), [
    'emergency alert', 'emergency notice', 'safety message', 'save emergency',
  ]);
});

test('BR5.7 BR5.9 only the first part of the alert has the button, with the key of the message', () => {
  const { sent } = run(privately({ text: LONG }, 4294967295), DONE);
  assert.deepEqual(sent.map(({ buttons }) => buttons), [[], [[['Open a case', 'open:tg-4294967295']]], []]);
  assert.match(sent[1].text, /No case is open yet/);
});

test('BR5.9 an email address with an emergency word is no emergency, but the words around it are', () => {
  const isEmergency = (text) => run(privately({ text }), { ...DONE, '/submit': { result: 'done' } }).steps[0] === 'Safety message';
  const normal = [
    'gas@mail.example', ' Gas@Mail.Example ', 'fire.smith@mail.example', 'smith-gas@mail.example', 'smith@gas.example',
    'smith@smoke-fire.example', 'gas＠mail.example', 'My address is gas@mail.example, the roof leaks',
    'stuck in gas@mail.example the lift',
  ];
  const emergencies = [
    'I smell gas, write to gas@mail.example', 'gas@mail.example\nfire', 'GAS!me@mail.example', 'me@mail.example,fire',
    'gas @ home', 'gas@home', 'fire/me@mail.example',
  ];
  for (const text of normal) assert.ok(!isEmergency(text), text);
  for (const text of emergencies) assert.ok(isEmergency(text), text);
  assert.deepEqual(run(privately({ photo: [{}], caption: 'gas@mail.example' })).steps, []);
});

test('BR5.9 a very long text without an address is checked quickly', () => {
  const start = performance.now();
  for (const text of ['a'.repeat(4096), 'a.'.repeat(2048), `${'a.'.repeat(1000)}@${'a.'.repeat(1000)}1`]) {
    run(privately({ text }), { '/submit': { result: 'done' } });
  }
  assert.ok(performance.now() - start < 1000);
});

// The reading side of the contract, as the service must do it. The Python tests use the same samples.
const HEADING = new RegExp(
  '^To the committee head\nEMERGENCY MESSAGE\nNo case is open yet\\. Press "Open a case" to open one\\.\n'
  + '(Continued in the next message\n)?From: (?:apartment ([1-9]|10)|not signed in|sender not checked)\n\n([^]+)$',
);
function readAlert(alertText) {
  const [, continued, apartment, text] = HEADING.exec(alertText.replaceAll('\u200b', '')) ?? [];
  if (text === undefined) return null;
  return { apartment: apartment ? Number(apartment) : null, shortened: continued !== undefined, text };
}

for (const { name, input, parts, readBack } of samples) {
  test(`BR5.8 from the flow to the service and back: ${name}`, () => {
    const text = joined(input.text);
    const alerts = run(privately({ text }), { ...DONE, '/sender': input.sender }).sent.slice(1);
    assert.deepEqual(alerts.map((alert) => shown(alert.text)), parts.map(joined));
    assert.ok(alerts.every((alert) => shown(alert.text).length <= 4096));

    const [[[, value]]] = alerts[0].buttons;
    const pressed = run(press(value, { date: DATE, text: shown(alerts[0].text) }), { '/submit': { result: 'done' } });
    const { body } = pressed.calls[0];
    assert.equal(body.button, 'open:tg-7');
    assert.equal(body.alertText, joined(parts[0]));
    assert.deepEqual(readAlert(body.alertText), { ...readBack, text: joined(readBack.text) });
  });
}

test('BR5.8 nothing is read from a text without the exact heading', () => {
  for (const { name, alertText } of unreadable) assert.equal(readAlert(alertText), null, name);
});

test('E1 BR5.8 a press without the text of the alert has an empty alertText, never a caption', () => {
  const alertText = (message) => run(press('open:tg-7', message), { '/submit': { result: 'done' } }).calls[0].body.alertText;
  assert.equal(alertText({ date: 0 }), '');
  assert.equal(alertText({ date: DATE }), '');
  assert.equal(alertText({ date: DATE, caption: 'I smell gas' }), '');
  const cut = alertText({ date: DATE, text: `x${'😀'.repeat(2100)}` });
  assert.equal(cut, `x${'😀'.repeat(2047)}`); // at most 4,096, and no half character
});

test('E1 only the button "Open a case" sends the text of its message', () => {
  for (const data of ['approve:1:1', 'correct:1:1', 'setplace:1:1:roof', 'reopen:1']) {
    const { body } = run(press(data, { date: DATE, text: 'Case 1' }), { '/submit': { result: 'done' } }).calls[0];
    assert.deepEqual(Object.keys(body), ['messageKey', 'kind', 'account', 'receivedAt', 'button'], data);
  }
});

test('E1 E2 a button press that needs more work is continued like a text', () => {
  const answers = { '/submit': { result: 'more_work' }, '/continue': { result: 'done' } };
  const seen = run(press('setpayer:1:1:shared', { date: DATE }), answers);
  assert.deepEqual(seen.steps, ['Answer button', '/submit', '/continue', 'Deliver']);
  assert.deepEqual(seen.calls[1].body, { messageKey: 'tg-8' });
  const second = run(press('setpayer:1:1:shared', { date: DATE }), { ...answers, '/submit': [{}, { result: 'more_work' }] });
  assert.deepEqual(second.steps, ['Answer button', '/submit', '/submit', '/continue', 'Deliver']);
});

test('BR10.7 the safety message is the only text that this flow sends to a resident', () => {
  const toHead = "={{ $('Settings').first().json.committeeHeadChat }}";
  const senders = flow.nodes.filter(({ parameters }) => parameters.operation === 'sendMessage');
  assert.deepEqual(senders.filter(({ parameters }) => parameters.chatId !== toHead).map(({ name }) => name), ['Safety message']);
});

test('BR11.13 an address or a code that was not saved is hidden, and not in the log', () => {
  for (const text of ['resident@mail.example', '123456', '123 456']) {
    const seen = run(privately({ text }), { '/submit': { result: 'not_saved' } });
    assert.match(seen.sent[0].text, /\n\[(?:address|number) hidden\]$/);
    assert.ok(!JSON.stringify([seen.sent, seen.log]).includes(text));
  }
});
