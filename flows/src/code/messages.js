// The waiting messages, ready for Telegram. No message: the flow ends here.
const { messages } = $input.first().json;
return (Array.isArray(messages) ? messages : []).map(({ id, chat, text, buttons }) => {
  const list = (buttons ?? []).flat();
  return { json: { id, chat, message: plain(text), count: String(list.length), buttons: list } };
});
