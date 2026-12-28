// The service did not confirm the message, so the committee head gets it directly (BR11.6).
// It can be an address or a sign-in code, so both are hidden (BR11.13).
const sent = $('Sort message').first().json;
if (sent.route === 'button') {
  return [{ json: { message: 'To the committee head\nFairShare could not confirm this press. Look at the newest message about the case, then press again if it is still needed.' } }];
}
const text = sent.text
  .replace(/[^\s@]+@[^\s@]+/gu, '[address hidden]')
  .replace(/\p{Nd}(?:[ \p{Pd}]?\p{Nd}){5,}/gu, '[number hidden]');
const heading = 'To the committee head\nSender not checked, not saved. FairShare could not save this message:\n';
return withHeading(heading, 'To the committee head\nSender not checked, not saved, continued:\n', text);
