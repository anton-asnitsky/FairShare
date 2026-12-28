// Only after Telegram accepted the notice, so a notice that failed is sent again.
$getWorkflowStaticData('global').noticeSent = $('Count failures').first().json.down;
return [];
