// The four flows: their nodes, and what follows after what.
// `next` lists the followers of each output: [[output 0], [output 1], ...].
import * as n from './nodes.mjs';

const SENT = "$('Sort message').first().json";
const SAFETY = `To the sender
This sounds like an emergency. Leave the danger and call the emergency services now:
Fire and gas: 102
Ambulance: 101
Police: 100
If you are stuck in the lift, press the alarm button and stay calm.
The committee head gets your message too.`;

const submit = () =>
  n.callService(
    'POST',
    '/submit',
    8000,
    `(({ route, messageKey, account, receivedAt, text, button }) =>
      ({ messageKey, kind: route, account, receivedAt, ...(route === 'text' ? { text } : { button }) }))(${SENT})`,
  );
const isSaved = (name) => n.onlyIf(name, "['done', 'more_work', 'ignored', 'refused'].includes($json.result)");

export const flows = (serviceUrl) => ({
  messages: {
    'Telegram Trigger': [n.telegramTrigger(), [['Settings']]],
    Settings: [n.settings(serviceUrl, true), [['Sort message']]],
    'Sort message': [n.runCode('sort-message'), [['Kind']]],
    Kind: [n.choose('$json.route', ['emergency', 'button', 'text']), [['Safety message'], ['Answer button'], ['Submit']]],

    // Workflow 2: the safety message goes out before any call to another part (BR5.3).
    'Safety message': [n.safetyMessage(SAFETY), [['Sender'], ['Sender', 'Note failure']]],
    Sender: [n.callService('POST', '/sender', 3000, `{ account: ${SENT}.account }`), [['Alert text']]],
    'Alert text': [n.runCode('alert-text'), [['Alert']]],
    // The second part of a long alert is sent whatever happened to the first, and before anything is logged.
    Alert: [n.tellHead(), [['Long alert'], ['Long alert', 'Note failure']]],
    'Long alert': [n.onlyIf('long alert', "$('Alert text').first().json.rest !== undefined"), [['Second alert'], []]],
    'Second alert': [n.tellHead("={{ $('Alert text').first().json.rest }}"), [[], ['Note failure']]],

    // Workflow 1, steps 4 to 6: save first, then read. One more try with the same key.
    'Answer button': [n.answerButton(), [['Submit']]],
    Submit: [submit(), [['Saved']]],
    Saved: [isSaved('saved'), [['More work'], ['Submit again']]],
    'Submit again': [submit(), [['Saved now']]],
    'Saved now': [isSaved('saved now'), [['More work'], ['Not saved text']]],
    'More work': [n.onlyIf('more work', "$json.result === 'more_work'"), [['Continue'], ['Deliver']]],
    Continue: [n.callService('POST', '/continue', 60000, `{ messageKey: ${SENT}.messageKey }`), [['Deliver']]],

    'Not saved text': [n.runCode('not-saved-text'), [['Not saved message', 'Note failure']]],
    'Not saved message': [n.tellHead(), [['Long text'], ['Long text', 'Note failure']]],
    'Long text': [
      n.onlyIf('long text', "$('Not saved text').first().json.rest !== undefined"),
      [['Second not saved message'], ['Deliver']],
    ],
    'Second not saved message': [
      n.tellHead("={{ $('Not saved text').first().json.rest }}"),
      [['Deliver'], ['Deliver', 'Note failure']],
    ],

    Deliver: [n.runDeliver(), [[], ['Note failure']]],
    'Note failure': [n.runCode('note-failure'), [['Write log']]],
    'Write log': [n.writeLog(), []],
  },

  // Workflow 10. Each round takes one message for each chat, so they stay in their order.
  deliver: {
    'Called by a flow': [n.calledByFlow(), [['Settings']]],
    Settings: [n.settings(serviceUrl, false), [['Collect']]],
    Collect: [n.callService('POST', '/collect', 8000, null, { executeOnce: true }), [['Collected']]],
    // Messages that were handed over and not reported are given out again after 2 minutes (BR11.5).
    Collected: [n.onlyIf('collected', 'Array.isArray($json.messages)'), [['Messages'], ['No list']]],
    'No list': [n.stop('The service gave no list of messages'), []],
    Messages: [n.runCode('messages'), [['Buttons']]],
    Buttons: [n.choose('$json.count', ['0', '1', '2', '3']), [['Send'], ['Send 1'], ['Send 2'], ['Send 3']]],
    Send: [n.deliverMessage(0), [['Delivery result']]],
    'Send 1': [n.deliverMessage(1), [['Delivery result']]],
    'Send 2': [n.deliverMessage(2), [['Delivery result']]],
    'Send 3': [n.deliverMessage(3), [['Delivery result']]],
    'Delivery result': [n.runCode('delivery-result', true), [['Report delivery']]],
    'Report delivery': [
      n.callService('POST', '/delivery', 8000, '{ id: $json.id, outcome: $json.outcome }'),
      [['Collect']],
    ],
  },

  timer: {
    'Every minute': [n.everyMinute(), [['Settings']]],
    Settings: [n.settings(serviceUrl, true), [['Finish open work']]],
    'Finish open work': [n.callService('POST', '/timer', 50000), [['Finished']]],
    Finished: [n.onlyIf('finished', '$json.finished !== undefined'), [['Deliver'], ['Deliver', 'Note failure']]],
    Deliver: [n.runDeliver(true), [['Delivered']]],
    Delivered: [n.onlyIf('delivered', '$json.error === undefined'), [['Count failures'], ['Count failures', 'Note failure']]],
    'Count failures': [n.runCode('count-deliveries'), [['Notice']]],
    Notice: [n.tellHead(), [['Remember notice'], ['Note failure']]],
    'Remember notice': [n.runCode('remember-notice'), []],
    'Note failure': [n.runCode('note-failure'), [['Write log']]],
    'Write log': [n.writeLog(), []],
  },

  health: {
    'Every minute': [n.everyMinute(), [['Settings']]],
    Settings: [n.settings(serviceUrl, true), [['Check']]],
    Check: [n.callService('GET', '/health', 10000), [['Count failures']]],
    'Count failures': [n.runCode('count-failures'), [['Notice']]],
    Notice: [n.tellHead(), [['Remember notice'], ['Note failure']]],
    'Remember notice': [n.runCode('remember-notice'), []],
    'Note failure': [n.runCode('note-failure'), [['Write log']]],
    'Write log': [n.writeLog(), []],
  },
});
