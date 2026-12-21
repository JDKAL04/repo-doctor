// Everything from a repo or an AI is put on the page as text, never as HTML.
const $ = (id) => document.getElementById(id);

const real = (children) => children.filter((c) => c !== null && c !== undefined && c !== false && c !== '');
const fill = (node, ...children) => node.replaceChildren(...real(children));

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name === 'on') for (const [event, run] of Object.entries(value)) node.addEventListener(event, run);
    else if (name in node && name !== 'list') node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...real(children));
  return node;
}

/** Text with `code` in it, as nodes. */
const rich = (text) => text.split(/`([^`\n]+)`/).map((part, i) => (i % 2 ? el('code', {}, part) : part)).filter((part) => part !== '');

function link(url, text) {
  const safe = /^https:\/\/github\.com\//.test(url) ? url : '#';
  return el('a', { href: safe, target: '_blank', rel: 'noopener' }, text);
}

/** Send a request and call each(message) for every JSON line that comes back. */
async function ask(path, body, each) {
  let response;
  try {
    response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch {
    return each({ error: 'The server did not answer. Is it still running?' });
  }
  if (response.status === 429) return each({ error: 'That was a lot of requests. Please wait ten minutes, or open the example review below.' });
  if (!response.ok) return each({ error: 'The server refused that request.' });
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = '';
  let finished = false;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = (rest + value).split('\n');
      rest = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const message = JSON.parse(line);
        finished ||= !('step' in message);
        each(message);
      }
    }
  } catch { /* handled below */ }
  if (!finished) each({ error: 'The connection was lost before it finished. Please try again.' });
}

function addStep(list, text) {
  list.querySelector('.now')?.classList.remove('now');
  list.append(el('li', { className: 'now' }, text));
}

// --- A finding -----------------------------------------------------------------------------------

const IMPACT = { high: 'High impact', medium: 'Medium impact', low: 'Low impact' };

function codeLines({ context, number }) {
  return el('ol', { className: 'lines mono' }, ...context.map(([n, text]) =>
    el('li', { className: n === number ? 'mark' : '' }, el('span', { ariaHidden: 'true' }, String(n)), el('span', {}, text || ' '))));
}

function findingCard(finding, { detail, onDraft } = {}) {
  const title = [el('p', { className: 'impact' }, IMPACT[finding.impact]), el('h4', {}, ...rich(finding.title))];
  const more = detail?.includes(',') && detail; // the first place is shown as code
  const quote = !finding.place && !finding.check && finding.seen;
  const sources = finding.sources.length > 0 && el('p', { className: 'sources' }, 'Based on ',
    ...finding.sources.flatMap((s, i) => [i ? ', ' : '', link(s.url, `${s.source}: ${s.section.split(' > ').pop() || s.title}`)]));
  const card = el('article', { className: `finding ${finding.impact}${finding.place ? '' : ' whole'}` },
    el('div', { className: 'where' }, ...(finding.place ? [codeLines(finding.place)] : title),
      (finding.place ? more : detail || quote) && el('p', { className: 'detail mono' }, finding.place ? `Also: ${more}` : detail || quote)),
    el('div', {}, ...(finding.place ? title : []),
      el('p', { className: 'problem' }, ...rich(finding.problem)),
      el('p', { className: 'change' }, el('b', {}, 'Fix: '), ...rich(finding.change)),
      sources));
  if (onDraft && finding.can_draft) {
    const button = el('button', { type: 'button', className: 'plain', on: { click: () => onDraft(card, button) } }, 'Draft this change');
    card.lastChild.append(el('p', { className: 'act' }, button));
  }
  return card;
}

// --- The review ----------------------------------------------------------------------------------

function groups(findings) {
  const found = new Map();
  for (const finding of findings) {
    const path = finding.place?.path ?? '';
    if (!found.has(path)) found.set(path, []);
    found.get(path).push(finding);
  }
  return found;
}

function showReview(review, note) {
  const details = Object.fromEntries(review.checks.map((c) => [c.check, c.detail]));
  const passed = review.checks.filter((c) => c.ok);
  const count = review.suggestions.length;
  const result = $('result');
  fill(result,
    el('h2', { className: 'repo' }, link(`https://github.com/${review.repo}`, review.repo)),
    review.summary && el('p', { className: 'summary' }, ...rich(review.summary)),
    note && el('p', { className: 'sources' }, note),
    el('p', { className: 'tally' }, `${count === 0 ? 'Nothing important to fix' : count === 1 ? '1 thing to fix' : `${count} things to fix`}. `
      + `${passed.length} of ${review.checks.length} automatic checks passed.`),
    ...[...groups(review.suggestions)].map(([path, findings]) => el('section', { className: 'group' },
      el('h3', { className: path ? 'path' : '' }, path || 'The repo as a whole'),
      ...findings.map((finding) => findingCard(finding, {
        detail: details[finding.check],
        onDraft: (card, button) => startDraft(review, finding, card, button),
      })))),
    el('div', { className: 'notes' }, ...review.notes.map((n) => el('p', {}, n))),
    passed.length > 0 && el('details', {}, el('summary', {}, `The ${passed.length} checks that passed`),
      el('ul', { className: 'passed' }, ...passed.map((c) => el('li', {}, c.check)))),
    el('p', { className: 'again' }, el('button', { type: 'button', on: { click: startOver } }, 'Review another repo')));
  for (const id of ['work', 'ask', 'example', 'how', 'how-link']) $(id).hidden = true;
  result.hidden = false;
  result.focus({ preventScroll: true });
  window.scrollTo({ top: 0 });
}

function startOver() {
  $('result').hidden = true;
  for (const id of ['ask', 'example', 'how', 'how-link']) $(id).hidden = false;
  window.scrollTo({ top: 0 });
  $('repo').select();
}

async function startReview(repo) {
  $('error').textContent = '';
  for (const id of ['ask', 'example', 'how', 'result', 'how-link']) $(id).hidden = true;
  $('work').hidden = false;
  $('work-repo').textContent = repo.replace(/^(https?:\/\/)?(www\.)?github\.com\//i, '').replace(/\/+$/, '');
  $('steps').replaceChildren();
  window.scrollTo({ top: 0 });
  await ask('/api/review', { repo }, (message) => {
    if (message.step) addStep($('steps'), message.step);
    if (message.review) showReview(message.review);
    if (message.error) {
      $('work').hidden = true;
      startOver();
      $('error').textContent = message.error;
    }
  });
}

// --- A draft -------------------------------------------------------------------------------------

function startDraft({ repo, commit }, finding, card, button) {
  button.disabled = true;
  const panel = el('div', { className: 'draft', ariaLive: 'polite' });
  card.querySelector('.draft')?.remove();
  card.append(panel);
  const { title, problem, change, seen } = finding;
  const request = { repo, commit, suggestion: { title, problem, change, seen }, talk: [] };
  runDraft(request, panel, 'Draft suggestion number 1.', () => { button.disabled = false; });
}

async function runDraft(request, panel, text, done = () => {}) {
  const steps = el('ol', { className: 'steps' });
  panel.replaceChildren(steps);
  addStep(steps, 'Reading the repo again');
  await ask('/api/draft', { ...request, text }, (message) => {
    if (message.step) {
      addStep(steps, message.step);
      return;
    }
    done();
    const answer = message.draft ? `I drafted this:\n${message.draft.diff}` : message.said;
    if (answer) request.talk = [...request.talk, { who: 'user', said: text }, { who: 'editor', said: answer.slice(0, 6000) }].slice(-10);
    if (message.draft) showDraft(request, panel, message);
    else panel.replaceChildren(el('p', { className: 'said' }, ...rich(message.said ?? message.error)), replyForm(request, panel, 'Your answer'));
  });
}

function replyForm(request, panel, label) {
  const id = `reply-${crypto.randomUUID()}`;
  const input = el('input', { id, type: 'text', maxLength: 2000, autocomplete: 'off' });
  return el('form', {
    className: 'reply',
    on: { submit: (event) => { event.preventDefault(); if (input.value.trim()) runDraft(request, panel, input.value.trim()); } },
  }, el('label', { htmlFor: id }, label), el('div', { className: 'line' }, input, el('button', { type: 'submit', className: 'plain' }, 'Send')));
}

function warning(title, items) {
  return items?.length > 0 && el('div', { className: 'warn' }, el('p', {}, title), el('ul', {}, ...items.map((i) => el('li', {}, ...rich(i)))));
}

function showDraft(request, panel, { draft, chat }) {
  const lines = draft.diff.split('\n');
  const added = lines.filter((l) => l.startsWith('+') && !l.startsWith('+++ b/')).map((l) => l.slice(1)).join('\n');
  const outcome = el('div', { role: 'status' });
  const copy = el('button', {
    type: 'button',
    className: 'plain',
    on: { click: async () => {
      await navigator.clipboard.writeText(added);
      copy.textContent = 'Copied';
      setTimeout(() => { copy.textContent = 'Copy the new text'; }, 2000);
    } },
  }, 'Copy the new text');
  const open = chat && el('button', { // only when it runs on your own computer
    type: 'button',
    on: { click: async () => {
      open.disabled = true;
      outcome.replaceChildren(el('p', { className: 'opened' }, 'Opening the pull request on GitHub'));
      await ask('/api/approve', { chat, draft: draft.id }, (message) => {
        if (message.opened) {
          open.remove();
          outcome.replaceChildren(el('p', { className: 'opened' }, 'Pull request opened: ', link(message.opened, message.opened)));
        } else if (message.error) {
          open.disabled = false;
          outcome.replaceChildren(el('p', { className: 'error' }, message.error));
        }
      });
    } },
  }, 'Open this pull request on GitHub');
  fill(panel,
    el('h5', {}, draft.title),
    el('p', { className: 'reason' }, draft.reason),
    el('ol', { className: 'diff mono', tabIndex: 0, ariaLabel: 'The exact change' }, ...lines.map((l) => el('li', {
      className: /^(\+\+\+ |--- |@@)/.test(l) ? 'head' : l.startsWith('+') ? 'add' : l.startsWith('-') ? 'del' : '',
    }, l || ' '))),
    warning('Problems found by code', draft.mistakes),
    warning('Check that these lines are true', draft.unsupported),
    draft.unsupported === null && el('p', { className: 'warn' }, 'The claim check did not finish, so read this one closely.'),
    el('div', { className: 'buttons' }, open, copy),
    outcome,
    replyForm(request, panel, 'Want something different?'));
}

// --- Start ---------------------------------------------------------------------------------------

$('form').addEventListener('submit', (event) => {
  event.preventDefault();
  const repo = $('repo').value.trim();
  if (!repo) {
    $('error').textContent = 'Paste a link to a public GitHub repo first.';
    $('repo').focus();
  } else startReview(repo);
});

$('open-example').addEventListener('click', async () => {
  const review = await (await fetch('example.json')).json();
  showReview(review, 'Saved on 22 December 2026, from an archived teaching project. A new review of it may find different things.');
});

$('example-finding').append(findingCard({
  impact: 'high',
  title: 'Files are deleted even when copying failed',
  problem: 'copy_all returns the files it could not copy, but the result is ignored. If the disk is full, the originals are deleted anyway and are lost.',
  change: 'Keep the returned list, and only delete the source folder when it is empty.',
  sources: [],
  place: {
    path: 'sync/backup.py',
    number: 24,
    context: [[21, ''], [22, 'def backup_and_clear(source, target):'], [23, '    copy_all(source, target)'], [24, '    shutil.rmtree(source)'], [25, '    print("Backup finished")']],
  },
}));
