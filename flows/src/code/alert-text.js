// One alert for each emergency, with the full text (BR5.4).
const sender = $input.first().json;
const { text } = $('Sort message').first().json;
let from = 'sender not checked';
if (sender.signedIn === true) from = `apartment ${sender.apartment}`;
if (sender.signedIn === false) from = 'not signed in';
const heading = `To the committee head\nEMERGENCY MESSAGE\nFrom: ${from}\nThis message was not saved as a case.\n`;
return withHeading(heading, 'To the committee head\nEmergency message, continued:\n', text);
