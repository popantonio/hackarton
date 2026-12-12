import assert from 'node:assert/strict';
import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { test } from 'node:test';
import { setTimeout as delay } from 'node:timers/promises';
import { createWorkspace } from './fixtures.mjs';
import { pipelineRoot } from './pipeline.mjs';
import { createDemoServer } from './server.mjs';

async function startDemo(t, workspace) {
  const server = createDemoServer(workspace);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise((resolve) => server.close(resolve)));
  const base = `http://127.0.0.1:${server.address().port}`;
  return {
    get: (path) => fetch(base + path),
    submit: (path, body, origin = base) => fetch(base + path, {
      method: 'POST', headers: { Origin: origin }, body, redirect: 'manual',
    }),
  };
}

async function readPage(app, path) {
  const response = await app.get(path);
  assert.equal(response.status, 200);
  return response.text();
}

async function followAction(app, html, action, destination) {
  assert.ok(html.includes(`<form action="${action}" method="post">`));
  const response = await app.submit(action);
  assert.equal(response.status, 303);
  assert.equal(response.headers.get('location'), destination);
  return readPage(app, destination);
}

function formAction(html, path) {
  const url = html.match(new RegExp(`action="(${path}\\?[^"]+)"`));
  assert.ok(url, `Expected a form for ${path}`);
  return url[1];
}

async function waitForStatus(app, status) {
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) {
    const page = await readPage(app, '/scenario');
    if (page.includes(`class="status">${status}<`)) return page;
    await delay(20);
  }
  assert.fail(`Scenario did not reach ${status}`);
}

async function upload(app, data, name) {
  const form = new FormData();
  form.set('csv', new Blob([data], { type: 'text/csv' }), name);
  return app.submit('/upload/file', form);
}

test('a fresh demo opens the upload screen and seeds all three screens', async (t) => {
  const app = await startDemo(t);
  const home = await app.get('/');
  assert.equal(new URL(home.url).pathname, '/upload');
  const upload = await home.text();
  assert.match(upload, /Fieldwork Festival/);
  assert.match(upload, /12 accepted · 0 skipped/);
  assert.match(upload, /href="\/scenario"/);
  assert.match(upload, /href="\/campaign"/);
  const scenario = await readPage(app, '/scenario');
  assert.match(scenario, /Latest simulated run/);
  assert.match(scenario, /€35 ticket · Festival comments/);
  const campaign = await readPage(app, '/campaign');
  assert.match(campaign, /Private draft/);
  assert.match(campaign, /Open Air Sessions/);
  assert.match(campaign, /Reservation target<\/dt><dd>120/);
  assert.equal((await app.get('/style.css')).headers.get('content-type'), 'text/css; charset=utf-8');
});

test('a sample upload feeds a simulated scenario and explicitly approved draft', async (t) => {
  const app = await startDemo(t);
  const upload = await followAction(app, await readPage(app, '/upload'), '/upload/chat', '/upload');
  assert.match(upload, /8 accepted · 0 skipped/);
  await followAction(app, await readPage(app, '/scenario'), '/scenario/after-hours?upload=chat', '/scenario');
  const scenario = await waitForStatus(app, 'completed');
  assert.match(scenario, /€48 ticket · Livestream chat/);
  assert.match(await readPage(app, '/campaign'), /Open Air Sessions/);
  const draft = await followAction(app, scenario, formAction(scenario, '/campaign/draft'), '/campaign');
  assert.match(draft, /Private draft/);
  assert.match(draft, /Ticket price<\/dt><dd>€48/);
  const preview = await followAction(app, draft, formAction(draft, '/campaign/email-preview'), '/campaign');
  assert.match(preview, /Confirm your reservation for After Hours/);

  await followAction(app, upload, '/upload/comments', '/upload');
  await followAction(app, await readPage(app, '/scenario'), '/scenario/open-air?upload=comments', '/scenario');
  assert.equal(await readPage(app, '/campaign'), preview);
});

test('a stale tab cannot run with a different upload or approve a different scenario', async (t) => {
  const app = await startDemo(t);
  const draft = await readPage(app, '/campaign');
  await app.submit('/upload/chat');
  assert.equal((await app.submit('/scenario/after-hours?upload=comments')).status, 409);
  await app.submit('/scenario/after-hours?upload=chat');
  assert.equal((await app.submit('/campaign/draft?run=open-air-comments')).status, 409);
  assert.equal(await readPage(app, '/campaign'), draft);
});

test('unrecognized fixtures and cross-origin submissions leave the workspace intact', async (t) => {
  const app = await startDemo(t);
  const seed = await readPage(app, '/upload');
  assert.equal((await app.submit('/upload/missing')).status, 404);
  assert.equal((await app.submit('/upload/chat', undefined, 'https://example.com')).status, 403);
  assert.equal(await readPage(app, '/upload'), seed);
});

test('both shared CSV exports can be uploaded and the shared simulation fixture completes a custom offer', async (t) => {
  const app = await startDemo(t);
  for (const [filename, count] of [['comments.csv', 12], ['livestream_chat.csv', 8]]) {
    const csv = await readFile(resolve(pipelineRoot, 'fan_data/samples', filename));
    assert.equal((await upload(app, csv, filename)).status, 303);
    const summary = await readPage(app, '/upload');
    assert.ok(summary.includes(`<h3>${filename}</h3><p>${count} accepted · 0 skipped`));
  }
  const action = formAction(await readPage(app, '/scenario'), '/scenario/run');
  const shared = JSON.parse(await readFile(resolve(pipelineRoot, 'simulation/fixtures/demo.json'), 'utf8'));
  const form = new URLSearchParams({ ...shared.scenario, price_eur: '42,75' });
  assert.equal((await app.submit(action, form)).status, 303);
  const completed = await waitForStatus(app, 'completed');
  assert.ok(completed.includes(`${shared.scenario.headliner} · ${shared.scenario.concept}`));
  assert.match(completed, /€42.75 ticket · livestream_chat.csv/);
  assert.ok(completed.includes(`${shared.responses.length} of ${shared.panel.persona_count} simulated responses`));
  const draft = await followAction(app, completed, formAction(completed, '/campaign/draft'), '/campaign');
  assert.match(draft, /€42.75/);
});

test('partially usable and rejected files show physical line diagnostics without replacing a good upload', async (t) => {
  const app = await startDemo(t);
  const csv = 'source_type,text\ncomment,"More seats, please\nnear the stage"\nunknown,test';
  assert.equal((await upload(app, csv, 'mixed.csv')).status, 303);
  const active = await readPage(app, '/upload');
  assert.match(active, /1 accepted · 1 skipped/);
  assert.match(active, /Line 4 · Use comment or livestream_chat/);
  const rejected = await upload(app, 'source_type,text\ncomment,', 'empty.csv');
  assert.equal(rejected.status, 422);
  const errorPage = await rejected.text();
  assert.match(errorPage, /No usable rows/);
  assert.match(errorPage, /0 accepted · 1 skipped/);
  assert.match(errorPage, /Line 2 · Add message text/);
  const badHeader = await upload(app, 'text\nhello', 'missing.csv');
  assert.match(await badHeader.text(), /Add the missing CSV header\(s\) source_type/);
  assert.equal(await readPage(app, '/upload'), active);
});

test('invalid offers preserve the form and latest run', async (t) => {
  const app = await startDemo(t);
  const initial = await readPage(app, '/scenario');
  const path = formAction(initial, '/scenario/run');
  for (const [concept, price] of [[' ', '50'], ['Acoustic night', '0'], ['Acoustic night', '1.234']]) {
    const result = await app.submit(path, new URLSearchParams({ concept, price_eur: price }));
    assert.equal(result.status, 422);
    const page = await result.text();
    assert.match(page, /role="alert"/);
    assert.ok(page.includes(`value="${price}"`));
  }
  assert.equal(await readPage(app, '/scenario'), initial);
});

test('pending and failed runs cannot be approved and late work cannot replace a newer run', async (t) => {
  const jobs = [];
  const workspace = createWorkspace(new Date(), () => new Promise((resolve, reject) => jobs.push({ resolve, reject })));
  const app = await startDemo(t, workspace);
  const initialDraft = await readPage(app, '/campaign');
  const path = formAction(await readPage(app, '/scenario'), '/scenario/run');
  const submit = (values) => app.submit(path, new URLSearchParams({ ...values, price_eur: '0.50' }));
  assert.equal((await submit({ headliner: 'Night Tram' })).status, 303);
  const first = workspace.read().scenario.id;
  const pending = await waitForStatus(app, 'pending');
  assert.match(pending, /Check run status/);
  assert.doesNotMatch(pending, /Approve as private draft/);
  assert.equal((await app.submit(`/campaign/draft?run=${first}`)).status, 409);
  assert.equal((await submit({ concept: 'Day show' })).status, 303);
  const second = workspace.read().scenario.id;
  assert.notEqual(first, second);
  jobs[1].reject(new Error('Fixture unavailable'));
  jobs[0].resolve({ status: 'completed' });
  const failed = await waitForStatus(app, 'failed');
  assert.match(failed, /Day show/);
  assert.match(failed, /Submit the scenario again/);
  assert.doesNotMatch(failed, /Approve as private draft/);
  assert.equal((await app.submit(`/campaign/draft?run=${second}`)).status, 409);
  assert.equal(await readPage(app, '/campaign'), initialDraft);
});
