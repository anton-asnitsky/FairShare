// What Telegram said about one message (BR11.5). Anything unclear is tried again.
const NEVER = [
  'bot was blocked', 'chat not found', 'user is deactivated', "can't initiate conversation", 'forbidden',
];
const { id } = $('Messages').item.json;
const { ok, error } = $json;
if (ok === true) return { json: { id, outcome: 'delivered' } };
const reason = (typeof error === 'string' ? error : JSON.stringify(error ?? '')).toLowerCase();
return { json: { id, outcome: NEVER.some((words) => reason.includes(words)) ? 'unreachable' : 'retry' } };
