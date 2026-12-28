// Runs a finished n8n file with invented surroundings: the service, Telegram and the log table.
// It covers only what our flows use, and stops at anything it does not know.
import { readFileSync } from 'node:fs';

export const readFlow = (set, name) =>
  JSON.parse(readFileSync(new URL(`../../ready/${set}/${name}.json`, import.meta.url), 'utf8'));

class Stopped extends Error {}

export const SETTINGS = { serviceUrl: 'http://service.example', committeeHeadChat: 'head-chat' };

/**
 * `service(path, body)` returns the JSON answer, `telegram(call)` and `deliver()` anything; all may throw.
 * Returns what was sent, called, logged and delivered, in order, and why the flow stopped, if it did.
 */
export function runFlow(flow, trigger, surroundings = {}) {
  const { service = () => ({}), telegram = () => {}, deliver = () => {}, state = {} } = surroundings;
  const nodes = Object.fromEntries(flow.nodes.map((node) => [node.name, node]));
  const seen = { steps: [], calls: [], sent: [], log: [], deliveries: 0, stopped: null };
  const lastRun = {};

  function execute(node, items, from) {
    const context = (item) => ({
      $json: item?.json,
      $input: { all: () => items, first: () => items[0] },
      $prevNode: { name: from },
      $now: { toISO: () => new Date().toISOString() },
      $getWorkflowStaticData: () => state,
      $: (name) => ({
        first: () => {
          if (!lastRun[name]) throw new Error(`${name} has not run`);
          return lastRun[name][0];
        },
        get item() {
          let found = item;
          while (found && found.node !== name) found = found.parent;
          if (!found) throw new Error(`no paired item of ${name}`);
          return found;
        },
      }),
    });
    const value = (raw, item) => {
      if (Array.isArray(raw)) return raw.map((entry) => value(entry, item));
      if (raw && typeof raw === 'object') {
        return Object.fromEntries(Object.entries(raw).map(([key, entry]) => [key, value(entry, item)]));
      }
      if (typeof raw !== 'string' || !raw.startsWith('=')) return raw;
      const names = context(item);
      const evaluate = (code) => new Function(...Object.keys(names), `return (${code});`)(...Object.values(names));
      const whole = /^=\{\{((?:(?!\}\}).)*)\}\}$/s.exec(raw);
      return whole ? evaluate(whole[1]) : raw.slice(1).replace(/\{\{(.*?)\}\}/gs, (_, code) => evaluate(code));
    };
    const { parameters } = node;
    const outputs = [[], []];
    const pass = (output, json, item) => (outputs[output] ??= []).push({ json, parent: item, node: node.name });

    // Like n8n: a retry repeats the whole step with all its items, and only the first item decides.
    const attempt = (work) => {
      const once = (item) => {
        try {
          return work(value(parameters, item)) ?? {};
        } catch (error) {
          if (error instanceof ReferenceError || error instanceof TypeError || error instanceof SyntaxError) throw error;
          if (!node.onError) throw error;
          return { error: error.message };
        }
      };
      let made = items.map(once);
      for (let tries = node.retryOnFail ? node.maxTries : 1; tries > 1 && made[0]?.error; tries -= 1) made = items.map(once);
      made.forEach((json, i) => {
        const failed = json.error && Object.keys(json).every((key) => ['error', 'message', 'details'].includes(key));
        if (failed && node.onError === 'continueErrorOutput') pass(1, { ...items[i].json, ...json }, items[i]);
        else pass(0, json, items[i]);
      });
    };

    switch (node.type.replace('n8n-nodes-base.', '')) {
      case 'telegramTrigger':
      case 'scheduleTrigger':
      case 'executeWorkflowTrigger':
      case 'errorTrigger':
        items.forEach((item) => pass(0, item.json, item));
        break;
      case 'set':
        items.forEach((item) => {
          const own = parameters.assignments.assignments.map(({ name }) => [name, SETTINGS[name]]);
          pass(0, { ...(parameters.includeOtherFields && item.json), ...Object.fromEntries(own) }, item);
        });
        break;
      case 'code': {
        const run = (item) => {
          const names = context(item);
          return new Function(...Object.keys(names), parameters.jsCode)(...Object.values(names));
        };
        if (parameters.mode === 'runOnceForEachItem') items.forEach((item) => pass(0, run(item).json, item));
        else run(items[0]).forEach((made) => pass(0, made.json, items[0]));
        break;
      }
      case 'if':
        items.forEach((item) => pass(value(parameters.conditions, item).conditions[0].leftValue ? 0 : 1, item.json, item));
        break;
      case 'switch':
        items.forEach((item) => {
          const rules = parameters.rules.values.map((rule) => value(rule.conditions.conditions[0], item));
          const output = rules.findIndex((rule) => rule.leftValue === rule.rightValue);
          if (output >= 0) pass(output, item.json, item);
          // Like n8n: the extra output for everything else comes after those of the rules.
          else if (parameters.options.fallbackOutput === 'extra') pass(rules.length, item.json, item);
        });
        break;
      case 'httpRequest':
        attempt(({ url, method, jsonBody, options }) => {
          const path = url.replace(SETTINGS.serviceUrl, '');
          const body = jsonBody && JSON.parse(jsonBody);
          seen.calls.push({ path, method, body, timeout: options.timeout });
          seen.steps.push(path);
          return service(path, body);
        });
        break;
      case 'telegram':
        attempt((call) => {
          const rows = call.inlineKeyboard?.rows.map(({ row }) => row.buttons) ?? [];
          const buttons = rows.map((row) => row.map((b) => [b.text, b.additionalFields.callback_data]));
          const message = { operation: call.operation, chat: call.chatId, text: call.text, buttons };
          telegram(message);
          seen.sent.push(message);
          seen.steps.push(node.name);
          return { ok: true, result: { message_id: 1 } };
        });
        break;
      case 'dataTable':
        attempt(({ columns }) => {
          seen.steps.push(node.name);
          seen.log.push(columns.value);
        });
        break;
      case 'executeWorkflow':
        attempt(() => {
          seen.deliveries += 1;
          seen.steps.push('Deliver');
          return deliver();
        });
        break;
      case 'stopAndError':
        throw new Stopped(parameters.errorMessage);
      default:
        throw new Error(`unknown node type ${node.type}`);
    }
    if (node.alwaysOutputData && !outputs[0].length) pass(0, {}, items[0]);
    return outputs;
  }

  // Like n8n: the next step is the one highest up, then furthest left, and what follows it is
  // finished before the next branch starts.
  function visit(name, items, from) {
    const node = nodes[name];
    const outputs = execute(node, node.executeOnce ? items.slice(0, 1) : items, from);
    lastRun[name] = outputs.find((output) => output?.length) ?? [];
    const place = (to) => nodes[to].position;
    (flow.connections[name]?.main ?? [])
      .flatMap((next, output) => (outputs[output]?.length ? next.map((to) => ({ to: to.node, output })) : []))
      .sort((a, b) => place(a.to)[1] - place(b.to)[1] || place(a.to)[0] - place(b.to)[0])
      .forEach(({ to, output }) => visit(to, outputs[output], name));
  }

  try {
    visit(flow.nodes[0].name, [{ json: trigger }]);
  } catch (error) {
    if (!(error instanceof Stopped)) throw error;
    seen.stopped = error.message;
  }
  return seen;
}
