// One alert for each emergency, with the full text and the button "Open a case" (BR5.4, BR5.9).
// If the emergency could not be saved, the service reads this text again when the button is pressed (BR5.8).
// So its form is a contract with the service: change it only together with tests/u2/alert-samples.json.
const sender = $input.first().json;
const { text, messageKey } = $('Sort message').first().json;
let from = 'sender not checked';
if (sender.signedIn === true) from = `apartment ${sender.apartment}`;
if (sender.signedIn === false) from = 'not signed in';
const fixed = 'To the committee head\nEMERGENCY MESSAGE\nNo case is open yet. Press "Open a case" to open one.\n';
const [{ json }] = withHeading(
  `${fixed}From: ${from}\n`,
  'To the committee head\nEmergency message, continued:\n',
  text,
  `${fixed}Continued in the next message\nFrom: ${from}\n`,
);
return [{ json: { ...json, buttons: [{ label: 'Open a case', value: `open:${messageKey}` }] } }];
