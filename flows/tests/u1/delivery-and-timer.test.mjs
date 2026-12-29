// The flows "Deliver", "Timer" and "Health".
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFlow, runFlow } from './run-flow.mjs';

const message = (id, chat, text = 'Hello', values = []) => ({
  id, chat, text, buttons: values.length ? [values.map((value) => ({ label: value.split(':')[0], value }))] : [],
});

/** Like the service: one message at a time, and none for a chat until its last result is reported. */
function outbox(waiting) {
  const onTheWay = new Set();
  const results = [];
  const service = (path, body) => {
    if (path === '/collect') {
      const chats = new Set([...onTheWay].map((sent) => sent.chat));
      const messages = waiting.filter((m) => !onTheWay.has(m) && !chats.has(m.chat)).slice(0, 1);
      messages.forEach((m) => onTheWay.add(m));
      return { messages };
    }
    results.push([body.id, body.outcome]);
    const sent = waiting.find((m) => m.id === body.id);
    onTheWay.delete(sent);
    waiting.splice(waiting.indexOf(sent), 1);
    return { result: 'done' };
  };
  return { service, results };
}
const deliver = (waiting, telegram) => {
  const { service, results } = outbox(waiting);
  return { ...runFlow(readFlow('demo', 'deliver'), {}, { service, telegram }), results };
};

test('workflow 10: messages of one chat stay in their order, with 0 to 3 buttons', () => {
  const seen = deliver([
    message('a1', 'A', 'one', ['approve:1:1', 'reject:1:1']),
    message('b1', 'B', 'first of B'),
    message('a2', 'A', 'two', ['confirm:1:1', 'change:1:1', 'cancelsplit:1:1']),
    message('a3', 'A', 'three', ['close:1']),
    message('b2', 'B', 'second of B'),
  ]);
  const texts = (chat) => seen.sent.filter((sent) => sent.chat === chat).map((sent) => sent.text);
  assert.deepEqual(texts('A'), ['one', 'two', 'three']);
  assert.deepEqual(texts('B'), ['first of B', 'second of B']);
  assert.deepEqual(seen.sent.find((sent) => sent.text === 'two').buttons, [
    [['confirm', 'confirm:1:1'], ['change', 'change:1:1'], ['cancelsplit', 'cancelsplit:1:1']],
  ]);
  assert.deepEqual([...seen.results].sort(), ['a1', 'a2', 'a3', 'b1', 'b2'].map((id) => [id, 'delivered']));
});

test('BR4.10 the text is shown as plain text, without link previews', () => {
  const [sent] = deliver([message('a', 'A', '<a href="x">1 & 2</a>')]).sent;
  assert.equal(sent.text, '&lt;a href="x"&gt;1 &amp; 2&lt;/a&gt;');
  for (const node of readFlow('demo', 'deliver').nodes.filter((n) => n.type.endsWith('.telegram'))) {
    const { additionalFields } = node.parameters;
    assert.deepEqual(additionalFields, { appendAttribution: false, disable_web_page_preview: true, parse_mode: 'HTML' });
  }
});

test('BR11.5 the result of Telegram is reported', () => {
  const answers = {
    'Forbidden: bot was blocked by the user': 'unreachable', 'Bad Request: chat not found': 'unreachable',
    'Forbidden: user is deactivated': 'unreachable', 'Too Many Requests: retry after 5': 'retry',
    'connect ETIMEDOUT': 'retry', 'Bad Request: message is too long': 'retry',
  };
  for (const [problem, outcome] of Object.entries(answers)) {
    const seen = deliver([message('a', 'A'), message('b', 'B')], ({ chat }) => {
      if (chat === 'A') throw new Error(problem);
    });
    assert.deepEqual([...seen.results].sort(), [['a', outcome], ['b', 'delivered']]);
  }
});

test('NFR12 a send that fails for a moment is tried again at once, and nobody gets a message twice', () => {
  for (const [failures, outcome] of [[1, 'delivered'], [2, 'delivered'], [3, 'retry']]) {
    let left = failures;
    const seen = deliver([message('a', 'A', 'one', ['approve:1:1']), message('b', 'B')], ({ chat }) => {
      if (chat === 'A' && left-- > 0) throw new Error('connect ETIMEDOUT');
    });
    assert.deepEqual(seen.results, [['a', outcome], ['b', 'delivered']]);
    assert.deepEqual(seen.sent.map(({ chat }) => chat), outcome === 'retry' ? ['B'] : ['A', 'B']);
  }
});

test('E5 without messages nothing is sent, and that is no failure', () => {
  const seen = runFlow(readFlow('demo', 'deliver'), {}, { service: () => ({ messages: [] }) });
  assert.deepEqual([seen.sent, seen.calls.length, seen.stopped], [[], 1, null]);
});

test('E5 an answer without a list of messages stops the flow, so that its caller hears of it', () => {
  for (const answer of [{ error: 'refused' }, {}, { messages: null }, new Error('timeout')]) {
    const service = () => { if (answer instanceof Error) throw answer; return answer; };
    const seen = runFlow(readFlow('demo', 'deliver'), {}, { service });
    assert.deepEqual([seen.sent, seen.calls.length, seen.stopped], [[], 1, 'The service gave no list of messages']);
  }
});

test('E4 the timer finishes open work, then sends what is waiting', () => {
  const run = (service) => runFlow(readFlow('demo', 'timer'), {}, { service });
  const good = run(() => ({ finished: 1, left: 0 }));
  assert.deepEqual([good.steps, good.log], [['/timer', 'Deliver'], []]);
  const bad = run(() => { throw new Error('ECONNREFUSED'); });
  assert.deepEqual([bad.steps, bad.log.map((line) => line.step)], [['/timer', 'Deliver', 'Write log'], ['timer']]);
});

/** Runs the timer each minute: "ok", "undelivered" (Deliver fails) or "down" (the service fails too). */
function rounds(kinds, telegram) {
  const state = {};
  return kinds.map((kind) => {
    const service = () => { if (kind === 'down') throw new Error('no answer'); return { finished: 0, left: 0 }; };
    const deliver = () => { if (kind !== 'ok') throw new Error('Workflow is not active'); };
    const { sent, log } = runFlow(readFlow('demo', 'timer'), {}, { service, telegram, deliver, state });
    assert.equal(log.some((line) => line.step === 'delivery'), kind !== 'ok');
    assert.ok(sent.every(({ chat, text }) => chat === 'head-chat' && text.startsWith('To the committee head\n')));
    return sent.map(({ text }) => (text.includes('sent again') ? 'back' : 'notice')).join();
  });
}

test('BR11.8 three failed deliveries in a row give one notice, and one when it works again', () => {
  const bad = 'undelivered';
  assert.deepEqual(rounds(['ok', bad, bad, 'ok', bad, bad, bad, bad, 'ok', 'ok']), [
    '', '', '', '', '', '', 'notice', '', 'back', '',
  ]);
});

test('BR11.7 while the service is down only the flow Health gives a notice', () => {
  assert.deepEqual(rounds(['down', 'down', 'down', 'down', 'ok']), ['', '', '', '', '']);
});

test('BR11.8 a delivery notice that Telegram did not take is sent with the next round', () => {
  let tries = 0;
  const telegram = () => { tries += 1; if (tries <= 3) throw new Error('offline'); };
  assert.deepEqual(rounds(Array(5).fill('undelivered'), telegram), ['', '', '', 'notice', '']);
});

const OK = { service: 'ok', tables: 'ok', privateStore: 'ok' };

/** Runs one check each minute; "down" is no answer. Gives the first word that tells the notices apart. */
function checks(answers, telegram) {
  const state = {};
  return answers.map((answer) => {
    const service = () => { if (answer === 'down') throw new Error('no answer'); return answer; };
    const { sent } = runFlow(readFlow('demo', 'health'), {}, { service, telegram, state });
    assert.ok(sent.every(({ chat, text }) => chat === 'head-chat' && text.startsWith('To the committee head\n')));
    return sent.map(({ text }) => (text.includes('working again') ? 'back' : 'outage')).join();
  });
}

test('BR11.7 one notice after three failed checks in a row, and one when it works again', () => {
  assert.deepEqual(checks([OK, 'down', 'down', OK, 'down', 'down', 'down', 'down', 'down', OK, OK]), [
    '', '', '', '', '', '', 'outage', '', '', 'back', '',
  ]);
});

test('BR11.7 a store that fails counts as down, and a second outage is reported again', () => {
  const noTables = { ...OK, tables: 'failed' };
  const answers = [noTables, { error: 'refused' }, 'down', OK, noTables, noTables, noTables];
  assert.deepEqual(checks(answers), ['', '', 'outage', 'back', '', '', 'outage']);
});

test('BR11.7 a notice that Telegram did not take is sent with the next check', () => {
  let tries = 0;
  const telegram = () => { tries += 1; if (tries <= 3) throw new Error('offline'); };
  assert.deepEqual(checks(['down', 'down', 'down', 'down', 'down'], telegram), ['', '', '', 'outage', '']);
});
