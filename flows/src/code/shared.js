// Put in front of every code node by build.mjs.
const LIMIT = 4000; // Telegram allows 4096 characters

/** Shown as plain text: Telegram reads the message as HTML. */
const plain = (text) => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/** Text of a person without links, commands or names to click on, like as_data in texts.py (BR4.10). */
const BREAK = '\u200b';
const asData = (text) =>
  text
    .replace(/(?<=[\p{L}\p{N}_])([.:@])(?=[\p{L}\p{N}_/])/gu, `$1${BREAK}`)
    .replace(/(?<![\p{L}\p{N}_])([/@#$])(?=[\p{L}\p{N}_])/gu, `$1${BREAK}`);

/** Cuts a long text into parts, never in the middle of a character. */
function parts(text, room) {
  const found = [''];
  for (const character of text) {
    if (found.at(-1).length + character.length > room) found.push('');
    found[found.length - 1] += character;
  }
  return found;
}

/**
 * One message, and the rest of a long text for a second one. The heading names the reader (BR8.8).
 * They are two fields of one item, because n8n would try two items again only together.
 */
function withHeading(heading, next, text) {
  const room = LIMIT - heading.length;
  const [first, second, third] = parts(asData(text), room);
  const json = { message: plain(`${heading}\n${first}`) };
  if (second === undefined) return [{ json }];
  const SHORTENED = ' ... (shortened)';
  const rest = third === undefined ? second : parts(second, room - SHORTENED.length)[0] + SHORTENED;
  return [{ json: { ...json, rest: plain(`${next}\n${rest}`) } }];
}

/** Three failures in a row give one notice, and working again gives one more. */
function noticeAfterThree(state, works, whenDown, whenBack) {
  state.failures = works ? 0 : (state.failures ?? 0) + 1;
  const isDue = works ? state.noticeSent : state.failures >= 3 && !state.noticeSent;
  if (!isDue) return [];
  return [{ json: { down: !works, message: `To the committee head\n${works ? whenBack : whenDown}` } }];
}
