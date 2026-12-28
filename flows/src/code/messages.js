// The waiting messages, ready for Telegram. No message: the flow ends here.
// The buttons are put into rows of three again by the steps "Send 1" to "Send 12".
const { messages } = $input.first().json;
return (Array.isArray(messages) ? messages : []).map(({ id, chat, text, buttons }) => {
  const list = (buttons ?? []).flat();
  return { json: { id, chat, message: plain(text), count: String(list.length), buttons: list } };
});
