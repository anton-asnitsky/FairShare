// Short ways to write the n8n nodes that the four flows use.
import { readFileSync } from 'node:fs';

const code = (file) => readFileSync(new URL(`./code/${file}.js`, import.meta.url), 'utf8').replaceAll('\r\n', '\n');

const node = (type, typeVersion, parameters, more = {}) => ({ type, typeVersion, parameters, ...more });

// A failed step continues with { error }, and the next step decides.
const GO_ON = { onError: 'continueRegularOutput' };
const TWO_WAYS = { onError: 'continueErrorOutput' };
const AGAIN = { retryOnFail: true, maxTries: 3, waitBetweenTries: 1000 };

export const telegramTrigger = () =>
  node('n8n-nodes-base.telegramTrigger', 1.2, { updates: ['message', 'callback_query'], additionalFields: {} });

export const everyMinute = () =>
  node('n8n-nodes-base.scheduleTrigger', 1.2, { rule: { interval: [{ field: 'minutes', minutesInterval: 1 }] } });

export const whenAFlowFails = () => node('n8n-nodes-base.errorTrigger', 1, {});

export const calledByFlow = () => node('n8n-nodes-base.executeWorkflowTrigger', 1.1, { inputSource: 'passthrough' });

/** Values that are filled in by hand after the import. The chat number must never be in a file. */
export const settings = (serviceUrl, withHead) => {
  const names = { ...(serviceUrl && { serviceUrl }), ...(withHead && { committeeHeadChat: 'FILL_IN_AFTER_IMPORT' }) };
  const assignments = Object.entries(names).map(([name, value]) => ({ id: name, name, value, type: 'string' }));
  return node('n8n-nodes-base.set', 3.4, { assignments: { assignments }, includeOtherFields: true, options: {} });
};

export const runCode = (file, eachItem = false) =>
  node('n8n-nodes-base.code', 2, {
    ...(eachItem && { mode: 'runOnceForEachItem' }),
    jsCode: `${code('shared')}\n${code(file)}`,
  });

/** One call to the service. The secret is in the n8n credential, never here. */
export const callService = (method, path, timeout, body, more = {}) =>
  node(
    'n8n-nodes-base.httpRequest',
    4.2,
    {
      method,
      url: `={{ $('Settings').first().json.serviceUrl }}${path}`,
      authentication: 'genericCredentialType',
      genericAuthType: 'httpHeaderAuth',
      ...(body && { sendBody: true, specifyBody: 'json', jsonBody: `={{ JSON.stringify(${body}) }}` }),
      options: { timeout, response: { response: { neverError: true, responseFormat: 'json' } } },
    },
    { ...GO_ON, ...more },
  );

const button = (i) => ({
  text: `={{ $json.buttons[${i}].label }}`,
  additionalFields: { callback_data: `={{ $json.buttons[${i}].value }}` },
});

/** Rows of three. They are fixed: n8n drops an expression for the rows, and sends empty rows on. */
const inRows = (buttons) =>
  buttons.length ? [{ row: { buttons: buttons.slice(0, 3) } }, ...inRows(buttons.slice(3))] : [];

const sendMessage = (chatId, buttons, more) =>
  node(
    'n8n-nodes-base.telegram',
    1.2,
    {
      resource: 'message',
      operation: 'sendMessage',
      chatId,
      text: '={{ $json.message }}',
      ...(buttons && {
        replyMarkup: 'inlineKeyboard',
        inlineKeyboard: { rows: inRows(Array.from({ length: buttons }, (_, i) => button(i))) },
      }),
      additionalFields: { appendAttribution: false, disable_web_page_preview: true, parse_mode: 'HTML' },
    },
    more,
  );

/** To the committee head; a failure leaves through the second output. */
export const tellHead = (text = '={{ $json.message }}', buttons = 0) => {
  const made = sendMessage("={{ $('Settings').first().json.committeeHeadChat }}", buttons, { ...AGAIN, ...TWO_WAYS });
  made.parameters.text = text;
  return made;
};

/** One message at a time, because a retry repeats the step with all its messages. */
export const deliverMessage = (buttons) => sendMessage('={{ $json.chat }}', buttons, { ...AGAIN, ...GO_ON });

export const safetyMessage = (text) => {
  const made = sendMessage('={{ $json.chat }}', 0, { ...AGAIN, ...TWO_WAYS });
  made.parameters.text = text;
  return made;
};

export const answerButton = () =>
  node(
    'n8n-nodes-base.telegram',
    1.2,
    { resource: 'callback', operation: 'answerQuery', queryId: '={{ $json.callback }}', additionalFields: {} },
    GO_ON,
  );

const condition = (id, leftValue, operator, rightValue = '') => ({
  options: { caseSensitive: true, leftValue: '', typeValidation: 'strict', version: 2 },
  conditions: [{ id, leftValue, rightValue, operator }],
  combinator: 'and',
});

export const onlyIf = (name, expression) =>
  node('n8n-nodes-base.if', 2.2, {
    conditions: condition(name, `={{ ${expression} }}`, { type: 'boolean', operation: 'true', singleValue: true }),
    options: {},
  });

/** With `otherwise`, any other value leaves through one more output, the last; without it, the flow ends there. */
export const choose = (value, answers, otherwise) =>
  node('n8n-nodes-base.switch', 3.2, {
    rules: {
      values: answers.map((answer) => ({
        conditions: condition(answer, `={{ ${value} }}`, { type: 'string', operation: 'equals' }, answer),
        renameOutput: true,
        outputKey: answer,
      })),
    },
    options: otherwise ? { fallbackOutput: 'extra', renameFallbackOutput: otherwise } : {},
  });

/** Ends the flow as failed, so that the flow that called it hears of it. */
export const stop = (errorMessage) =>
  node('n8n-nodes-base.stopAndError', 1, { errorType: 'errorMessage', errorMessage });

/**
 * The flow is chosen by hand after the import, because its number differs in every n8n.
 * A failure leaves through the second output, or, with `always`, as { error } in the only one.
 */
export const runDeliver = (always = false) =>
  node(
    'n8n-nodes-base.executeWorkflow',
    1.2,
    {
      workflowId: { __rl: true, mode: 'list', value: '' },
      workflowInputs: { mappingMode: 'defineBelow', value: {}, matchingColumns: [], schema: [] },
      mode: 'once',
      options: { waitForSubWorkflow: true },
    },
    { ...(always ? { ...GO_ON, alwaysOutputData: true } : TWO_WAYS), executeOnce: true },
  );

const LOG_COLUMNS = { loggedAt: ['date', '={{ $now.toISO() }}'], step: ['string'], reason: ['string'] };

export const writeLog = () =>
  node(
    'n8n-nodes-base.dataTable',
    1,
    {
      resource: 'row',
      operation: 'insert',
      dataTableId: { __rl: true, mode: 'name', value: 'fairshare_log' },
      columns: {
        mappingMode: 'defineBelow',
        value: Object.fromEntries(
          Object.entries(LOG_COLUMNS).map(([name, [, value]]) => [name, value ?? `={{ $json.${name} }}`]),
        ),
        matchingColumns: [],
        schema: Object.entries(LOG_COLUMNS).map(([name, [type]]) => ({
          id: name, displayName: name, required: false, defaultMatch: false, display: true, canBeUsedToMatch: true, type,
        })),
        attemptToConvertTypes: false,
        convertFieldsToString: false,
      },
      options: {},
    },
    GO_ON,
  );
