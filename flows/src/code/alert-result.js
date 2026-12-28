// When did the committee head get the alert? No time if Telegram did not accept it; the emergency is saved anyway (BR5.6).
const { ok } = $input.first().json;
return [{ json: ok === true ? { alertedAt: new Date().toISOString() } : {} }];
