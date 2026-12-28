// The fifth flow: one message to the committee head when the flow "Messages" stopped with an error.
// n8n starts it, because it is chosen there as the error workflow. No other flow depends on it.
// To leave it out: delete its line in build.mjs, this file, tests/u1/problem.test.mjs and ready/*/problem.json.
// It has no code node and does not call the service, because these may be what failed.
import * as n from './nodes.mjs';

const PROBLEM = `To the committee head
FairShare stopped while it was working on a message or a button press.
It may be lost, and it could be an emergency. Please ask the residents, and check n8n.`;

const settings = () => {
  const made = n.settings(null, true);
  made.parameters.includeOtherFields = false; // nothing about the failure goes on (BR11.8)
  return made;
};

export const problem = () => ({
  problem: {
    'Error Trigger': [n.whenAFlowFails(), [['Settings']]],
    Settings: [settings(), [['Tell the committee head']]],
    'Tell the committee head': [n.tellHead(PROBLEM), []],
  },
});
