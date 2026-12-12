import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { test } from 'node:test';
import { campaignApi } from './campaigns.mjs';
import { createWorkspace } from './fixtures.mjs';
import { createDemoServer } from './server.mjs';

async function startDemo(t, workspace) {
  const server = createDemoServer(workspace);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise((resolve) => server.close(resolve)));
  const base = `http://127.0.0.1:${server.address().port}`;
  return {
    get: (path) => fetch(base + path),
    submit: (path, origin = base) => fetch(base + path, {
      method: 'POST', headers: { Origin: origin }, redirect: 'manual',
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

test('a fresh demo has a completed scenario to review and no campaign', async (t) => {
  const app = await startDemo(t);
  const home = await app.get('/');
  assert.equal(new URL(home.url).pathname, '/upload');
  const upload = await home.text();
  assert.match(upload, /Fieldwork Festival/);
  assert.match(upload, /3 sample rows/);
  assert.match(upload, /href="\/scenario"/);
  assert.match(upload, /href="\/campaign"/);
  const scenario = await readPage(app, '/scenario');
  assert.match(scenario, /Latest simulated run/);
  assert.match(scenario, /€35 ticket · Festival comments/);
  const campaign = await readPage(app, '/campaign');
  assert.match(campaign, /No campaign yet/);
  assert.doesNotMatch(campaign, /Publish campaign/);
  assert.match(scenario, /href="\/report"/);
  assert.equal((await app.get('/style.css')).headers.get('content-type'), 'text/css; charset=utf-8');
});

test('a sample upload feeds a simulated scenario and explicitly approved draft', async (t) => {
  const app = await startDemo(t);
  const upload = await followAction(app, await readPage(app, '/upload'), '/upload/chat', '/upload');
  assert.match(upload, /2 sample rows/);
  const scenario = await followAction(app, await readPage(app, '/scenario'), '/scenario/after-hours?upload=chat', '/scenario');
  assert.match(scenario, /completed/);
  assert.match(scenario, /€48 ticket · Livestream chat/);
  assert.match(await readPage(app, '/campaign'), /No campaign yet/);
  const report = await readPage(app, '/report');
  const draft = await followAction(app, report, formAction(report, '/campaign/draft'), '/campaign');
  assert.match(draft, /Private draft/);
  assert.match(draft, /Ticket price<\/dt><dd>€48/);
  assert.match(draft, /Reservation target<\/dt><dd>120/);
  const preview = await followAction(app, draft, formAction(draft, '/campaign/email-preview'), '/campaign');
  assert.match(preview, /Confirm your reservation for After Hours/);

  await followAction(app, upload, '/upload/comments', '/upload');
  await followAction(app, await readPage(app, '/scenario'), '/scenario/open-air?upload=comments', '/scenario');
  assert.equal(await readPage(app, '/campaign'), preview);
});

test('a stale tab cannot run with a different upload or approve a different scenario', async (t) => {
  const app = await startDemo(t);
  const draft = await readPage(app, '/campaign');
  const oldApproval = formAction(await readPage(app, '/report'), '/campaign/draft');
  await app.submit('/upload/chat');
  assert.equal((await app.submit('/scenario/after-hours?upload=comments')).status, 409);
  await app.submit('/scenario/after-hours?upload=chat');
  assert.equal((await app.submit(oldApproval)).status, 409);
  assert.equal(await readPage(app, '/campaign'), draft);
});

function segment(page, name) {
  const section = page.match(new RegExp(`<h2>${name}</h2>([\\s\\S]*?)</section>`));
  assert.ok(section, `Expected the ${name} segment`);
  return section[1];
}

test('the simulated report ranks objections and shows the right denominators for both offers', async (t) => {
  const app = await startDemo(t);
  const report = await readPage(app, '/report');
  assert.match(report, /<h1>Simulated report<\/h1>/);
  assert.match(report, /8 of 8 simulated responses across 4 segments/);
  const lineup = segment(report, 'lineup');
  assert.match(lineup, /4 of 4 simulated responses/);
  assert.match(lineup, /75% \(3 of 4\)/);
  assert.match(lineup, /<li>timing \(2\)<\/li><li>price \(1\)<\/li>/);
  assert.match(lineup, /Median willingness to pay<\/dt><dd>€60/);
  assert.match(lineup, /Willing to pay €35 or more<\/dt><dd>100% \(3 of 3\)/);
  const value = segment(report, 'value');
  assert.match(value, /33.33% \(1 of 3\)/);
  assert.match(value, /Median willingness to pay<\/dt><dd>€32.5/);
  assert.match(value, /50% \(1 of 2\)/);
  assert.match(segment(report, 'general'), /0% \(0 of 1\)/);
  assert.match(segment(report, 'general'), /Median willingness to pay<\/dt><dd>Unavailable/);
  assert.match(segment(report, 'access'), /0 of 0 simulated responses/);
  assert.doesNotMatch(segment(report, 'access'), /0%/);
  await app.submit('/scenario/after-hours?upload=comments');
  const rerun = await readPage(app, '/report');
  assert.match(segment(rerun, 'lineup'), /Willing to pay €48 or more<\/dt><dd>66.67% \(2 of 3\)/);
});

test('only explicit publication exposes a fan page, and later approvals preserve its snapshot', async (t) => {
  const app = await startDemo(t);
  const approve = formAction(await readPage(app, '/report'), '/campaign/draft');
  await app.submit(approve);
  const draft = await readPage(app, '/campaign');
  const publish = formAction(draft, '/campaign/publish');
  assert.doesNotMatch(draft, /href="\/c\//);
  assert.equal((await app.get('/c/' + publish.split('=')[1])).status, 404);
  assert.equal((await app.submit(publish, 'https://example.com')).status, 403);
  const published = await followAction(app, draft, publish, '/campaign');
  const [, link] = published.match(/href="(\/c\/[^"]+)"/);
  const publicPage = await readPage(app, link);
  assert.match(publicPage, /Open Air Sessions/);
  assert.match(publicPage, /Ticket price<\/dt><dd>€35/);
  assert.doesNotMatch(publicPage, /Organizer workspace|Festival comments|objections|email-preview|<form/);
  await app.submit(publish);
  await app.submit(approve);
  assert.equal(await readPage(app, '/campaign'), published);
  await app.submit('/scenario/after-hours?upload=comments');
  await app.submit(formAction(await readPage(app, '/report'), '/campaign/draft'));
  const replacement = await readPage(app, '/campaign');
  assert.match(replacement, /Private draft/);
  assert.doesNotMatch(replacement, /href="\/c\//);
  assert.equal((await app.submit(publish)).status, 409);
  assert.equal(await readPage(app, link), publicPage);
});

test('pending and failed scenarios cannot be approved by submitting a run ID directly', async (t) => {
  for (const status of ['pending', 'failed']) {
    const workspace = createWorkspace(undefined, { run: () => ({ id: 'unfinished', status }) });
    const app = await startDemo(t, workspace);
    assert.doesNotMatch(await readPage(app, '/report'), /Approve as private draft/);
    assert.equal((await app.submit('/campaign/draft?run=unfinished')).status, 409);
    assert.match(await readPage(app, '/campaign'), /No campaign yet/);
  }
});

test('the reservations API receives the reviewed offer and a failed publication leaves its draft private', async (t) => {
  const requests = [];
  const scenario = { headliner: 'Night Tram', concept: 'Day show', price_eur: 42.75 };
  const draft = { id: 'api-draft', status: 'draft', scenario: { ...scenario, id: 'run-42' },
    price_eur: 42.75, target: 120, deadline: '2027-01-08T00:00:00.000Z', public_slug: null };
  const replies = [[201, draft], [409, {}], [200, { ...draft, status: 'published', public_slug: 'fan-link' }]];
  const api = createServer(async (req, res) => {
    let body = '';
    for await (const chunk of req) body += chunk;
    requests.push([req.method, req.url, body && JSON.parse(body)]);
    const [status, payload] = replies.shift();
    res.writeHead(status, { 'Content-Type': 'application/json' }).end(JSON.stringify(payload));
  });
  api.listen(0, '127.0.0.1');
  await once(api, 'listening');
  t.after(() => new Promise((resolve) => api.close(resolve)));
  const campaigns = campaignApi(`http://127.0.0.1:${api.address().port}`, 'https://fans.example');
  const run = (_concept, upload) => ({ id: 'run-42', offer: scenario, status: 'completed', upload });
  const app = await startDemo(t, createWorkspace(new Date('2027-01-01T00:00:00Z'), { campaigns, run }));
  assert.equal((await app.submit('/campaign/draft?run=run-42')).status, 303);
  assert.deepEqual(requests[0], ['POST', '/api/campaigns', {
    scenario: draft.scenario, target: draft.target, deadline: draft.deadline,
  }]);
  const privatePage = await readPage(app, '/campaign');
  assert.match(privatePage, /Night Tram · Day show/);
  assert.match(privatePage, /Ticket price<\/dt><dd>€42.75/);
  const publish = formAction(privatePage, '/campaign/publish');
  assert.equal((await app.submit(publish)).status, 409);
  assert.equal(await readPage(app, '/campaign'), privatePage);
  const published = await followAction(app, privatePage, publish, '/campaign');
  assert.match(published, /href="https:\/\/fans.example\/c\/fan-link"/);
  assert.deepEqual(requests.slice(1), Array(2).fill(['POST', '/api/campaigns/api-draft/publish', '']));
});

test('a fixture draft cannot be published at its deadline', async (t) => {
  let now = new Date('2027-01-01T18:00:00Z');
  const app = await startDemo(t, createWorkspace(() => now));
  await app.submit(formAction(await readPage(app, '/report'), '/campaign/draft'));
  const draft = await readPage(app, '/campaign');
  now = new Date('2027-01-08T18:00:00Z');
  assert.equal((await app.submit(formAction(draft, '/campaign/publish'))).status, 409);
  assert.equal(await readPage(app, '/campaign'), draft);
});

test('unrecognized fixtures and cross-origin submissions leave the workspace intact', async (t) => {
  const app = await startDemo(t);
  const seed = await readPage(app, '/upload');
  assert.equal((await app.submit('/upload/missing')).status, 404);
  assert.equal((await app.submit('/upload/chat', 'https://example.com')).status, 403);
  assert.equal(await readPage(app, '/upload'), seed);
});
