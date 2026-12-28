// What arrived? Emergency words come first, before sign-in, price or place (BR5.1, BR8.10).
// Each message is looked at on its own, so every emergency gets its own alert (BR5.5).

// The fixed lists (BR5.2).
const HARMLESS = ['fire extinguisher', 'fire door', 'smoke detector', 'gas bill'];
const EMERGENCY = [
  'gas', 'fire', 'smoke', 'sparks', 'sparking',
  'trapped in the lift', 'stuck in the lift', 'trapped in the elevator', 'stuck in the elevator',
];
const whole = (words) => new RegExp(`(?<![\\p{L}\\p{N}])(?:${words.join('|')})(?![\\p{L}\\p{N}])`, 'gu');

// An email address is no message about gas or fire (BR5.9). Only what is surely an address is taken out:
// with a domain like mail.example, and without the marks that can end a sentence before it, as in "GAS!me@...".
const ADDRESS = /(?<![\p{L}\p{N}._%+'-])[\p{L}\p{N}._%+'-]+@[\p{L}\p{N}-]+(?:\.[\p{L}\p{N}-]+)*\.\p{L}{2,}/gu;

function isEmergency(text) {
  const words = text.normalize('NFKC').toLowerCase().replace(ADDRESS, ' | ').replace(/[\p{Pd}\s]+/gu, ' ');
  return whole(EMERGENCY).test(words.replace(whole(HARMLESS), ' | '));
}

/** The alert as Telegram gives it back with the press. Too old for Telegram: date 0 and no text (BR5.8). */
function alertText({ date, text }) {
  return date !== 0 && typeof text === 'string' ? parts(text, 4096)[0] : '';
}

function sort(update) {
  const key = `tg-${update.update_id}`;
  const press = update.callback_query;
  if (press) {
    if (press.message?.chat?.type !== 'private') return null; // BR3.2
    const button = String(press.data ?? '');
    // Telegram sends no time with a press, so the time of arrival counts.
    return {
      route: 'button', messageKey: key, account: String(press.from.id), chat: String(press.message.chat.id),
      receivedAt: new Date().toISOString(), button, callback: String(press.id),
      ...(button.startsWith('open:') && { alertText: alertText(press.message) }),
    };
  }
  const message = update.message;
  if (message?.chat?.type !== 'private') return null;
  const text = message.text ?? message.caption;
  if (typeof text !== 'string') return null; // BR4.8
  const emergency = isEmergency(text);
  if (!emergency && message.text === undefined) return null; // a caption is only checked for emergencies
  return {
    route: emergency ? 'emergency' : 'text', messageKey: key, account: String(message.from.id),
    chat: String(message.chat.id), receivedAt: new Date(message.date * 1000).toISOString(), text,
  };
}

return $input.all().map((item) => sort(item.json)).filter(Boolean).map((json) => ({ json }));
