// Looks for secrets and private data in everything that Git would publish:
//   node scripts/check-leaks.mjs             files
//   node scripts/check-leaks.mjs --history   files, and every line that was ever committed
// It also looks for the real values in .env, .env.test and private/, if they exist here;
// --patterns-only leaves those files closed.
// It names the place and the kind, never the value (NFR4).
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';

const KINDS = {
  'Telegram bot token': /(?<![\w-])\d{8,10}:[A-Za-z0-9_-]{35}(?![\w-])/,
  'Google key': /(?<![\w-])(?:AIza[\w-]{35}|AQ\.[\w-]{30,})/,
  'Google sign-in value': /(?<![\w-])(?:GOCSPX-[\w-]{20,}|ya29\.[\w-]{20,}|1\/\/0[\w-]{30,}|\d{6,}-[a-z0-9]{20,}\.apps\.googleusercontent\.com)/,
  'OpenAI key': /(?<![\w-])sk-(?!ant-)[\w-]{32,}/,
  'Other access key': /(?<![\w-])(?:sk-ant-[\w-]{28,}|gh[pousr]_\w{30,}|github_pat_\w{30,}|xox[abpr]-[\w-]{20,}|AKIA[0-9A-Z]{16})(?![\w-])/,
  'Private key': /-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----/,
  'Signed token': /(?<![\w-])eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}/,
};
// Only in our own files; the AI-DLC framework shows invented examples.
const OWN_KINDS = {
  'Email address': /[\w.+-]+@(?!(?:[\w-]+\.)*example(?:\.(?:com|org|net))?(?![\w.-]))[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/i,
  'Local user path': /(?:[A-Z]:[\\/]+Users[\\/]+|\/home\/|\/Users\/)(?!runner|me\/messages)[\w.-]+/i,
};
const OWN = /^(?:fairshare|experiment|flows|scripts|tests|docs|\.github|[^/]+$)/;

const git = (...args) => execFileSync('git', args, { encoding: 'utf8', maxBuffer: 2 ** 30 });

/** Private values of this PC: settings that are secrets or account numbers, linked accounts, and residents' addresses. */
function privateValues() {
  const values = new Set();
  for (const file of ['.env', '.env.test'].filter((name) => existsSync(name))) {
    for (const line of readFileSync(file, 'utf8').split(/\r?\n/)) {
      const [, name, value] = /^\s*(?:export\s+)?(\w+)\s*=\s*["']?(.*?)["']?\s*$/.exec(line) ?? [];
      if (/KEY|SECRET|TOKEN|PASSWORD|ACCOUNT|EMAIL|CHAT|TELEGRAM|SENDER|CLIENT_ID/i.test(name) && value.length >= 6) values.add(value);
    }
  }
  for (const file of existsSync('private') ? readdirSync('private').filter((name) => name.endsWith('.json')) : []) {
    const text = readFileSync(`private/${file}`, 'utf8');
    for (const [, number] of text.matchAll(/"telegramAccount"\s*:\s*"(\d{5,})"/g)) values.add(number);
    for (const [, address] of text.matchAll(/"\s*([^"\s@]+@[^"\s@]+)\s*"/g)) values.add(address);
  }
  return [...values].map((value) => value.toLowerCase()); // an address may be written in capitals elsewhere
}

const known = process.argv.includes('--patterns-only') ? [] : privateValues();
const found = new Set();

function check(place, line, isOwn) {
  const kinds = Object.entries({ ...KINDS, ...(isOwn && OWN_KINDS) });
  for (const [kind, pattern] of kinds) if (pattern.test(line)) found.add(`${place}: ${kind}`);
  const lower = line.toLowerCase();
  if (known.some((value) => lower.includes(value))) found.add(`${place}: a private value of this PC`);
}

const files = git('ls-files', '-z', '--cached', '--others', '--exclude-standard').split('\0').filter(Boolean);
for (const file of new Set(files)) {
  if (/(?:^|\/)(?:\.env(?!\.example$)[^/]*|(?:links|addresses|google-signin)[^/]*\.json)$|^(?:private|backups)\//.test(file)) {
    found.add(`${file}: a private file`);
  }
  if (!existsSync(file)) continue;
  const content = readFileSync(file);
  if (content.includes(0)) continue; // not a text
  content.toString('utf8').split('\n').forEach((line, i) => check(`${file}:${i + 1}`, line, OWN.test(file)));
}
if (process.argv.includes('--history')) {
  let commit = '';
  for (const line of git('log', '--all', '--patch', '--no-color', '--format=commit %h').split('\n')) {
    if (line.startsWith('commit ')) commit = line;
    else if (line.startsWith('+')) check(commit, line, false);
  }
}

for (const place of [...found].sort()) console.error(place);
console.log(found.size ? `Found ${found.size} places. Nothing may be published like this.` : `No leak in ${files.length} files.`);
process.exitCode = found.size ? 1 : 0;
