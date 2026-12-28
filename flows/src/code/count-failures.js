// Is FairShare down? (BR11.7)
const { service, tables, privateStore } = $input.first().json;
return noticeAfterThree(
  $getWorkflowStaticData('global'),
  service === 'ok' && tables === 'ok' && privateStore === 'ok',
  'FairShare is not working at the moment. New messages come to you directly, marked "not saved".',
  'FairShare is working again.',
);
