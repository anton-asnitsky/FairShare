// A line for the table fairshare_log. Only fixed words, never something from a message (BR11.8).
const REFUSED = 'Telegram did not accept the message';
const NOT_SENT = 'waiting messages could not be sent';
const NOTES = {
  'Safety message': ['safety message', REFUSED],
  'Alert': ['emergency alert', REFUSED],
  'Second alert': ['emergency alert', REFUSED],
  'Emergency saved now': ['save emergency', 'the service did not confirm it twice'],
  'Emergency notice': ['emergency notice', REFUSED],
  'Not saved text': ['save message', 'the service did not confirm it twice'],
  'Not saved message': ['not saved message', REFUSED],
  'Second not saved message': ['not saved message', REFUSED],
  'Deliver': ['delivery', NOT_SENT],
  'Delivered': ['delivery', NOT_SENT],
  'Finished': ['timer', 'the service did not answer'],
  'Notice': ['outage notice', REFUSED],
};
const [step, reason] = NOTES[$prevNode.name] ?? ['flow', 'unknown failure'];
return [{ json: { step, reason } }];
