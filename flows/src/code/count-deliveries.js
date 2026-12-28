// Can waiting messages be sent? (BR11.8) While the service is down, the flow Health tells it (BR11.7).
if ($('Finish open work').first().json.finished === undefined) return [];
return noticeAfterThree(
  $getWorkflowStaticData('global'),
  $input.first().json.error === undefined,
  'FairShare is working, but its messages cannot be sent at the moment. They are kept. Please check the flow Deliver in n8n.',
  'Waiting messages are sent again.',
);
