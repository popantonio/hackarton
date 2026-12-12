import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { pathToFileURL } from 'node:url';
import { concepts, createWorkspace } from './fixtures.mjs';
import { FormError, submitScenario, uploadFile } from './forms.mjs';
import { CampaignError, fixtureCampaigns } from './campaigns.mjs';
import { organizerWorkspaces, serverOptions } from './access.mjs';
import { renderPage, renderPublicCampaign } from './pages.mjs';
import { festivalProfiles } from './pipeline.mjs';

const resources = [
  ['/style.css', './style.css', 'text/css; charset=utf-8'],
  ['/prediction.js', './prediction.js', 'text/javascript; charset=utf-8'],
  ['/festival/crowd.webp', '../frontend/public/festival/crowd.webp', 'image/webp'],
  ['/festival/barlow-condensed-latin-700-normal.woff2', '../frontend/public/festival/barlow-condensed-latin-700-normal.woff2', 'font/woff2'],
  ['/festival/dm-sans-latin-wght-normal.woff2', '../frontend/public/festival/dm-sans-latin-wght-normal.woff2', 'font/woff2'],
];
const assets = new Map(resources.map(([url, file, type]) =>
  [url, { type, body: readFileSync(new URL(file, import.meta.url)) }]));
const organizerPages = new Set(['/', '/upload', '/scenario', '/report', '/campaign']);

function fixtureActions(workspace) {
  const { upload, scenario, campaign, samples } = workspace.read();
  const actions = new Map([
    ['/upload/file', { run: (req) => uploadFile(req, workspace) }],
    ['/scenario/run', { query: `upload=${upload.id}`, run: (req) => submitScenario(req, workspace, upload.id) }],
    ['/campaign/draft', { query: `run=${scenario.id}`, run: () => workspace.approveDraft() }],
  ]);
  if (campaign) {
    actions.set('/campaign/publish', { query: `id=${campaign.id}`, run: () => workspace.publish() });
    actions.set('/campaign/email-preview', { query: `run=${campaign.run_id}`, run: () => workspace.previewEmail() });
  }
  for (const sample of samples) {
    actions.set(`/upload/${sample.id}`, { run: () => workspace.loadUpload(sample) });
  }
  for (const concept of concepts) {
    actions.set(`/scenario/${concept.id}`, {
      query: `upload=${upload.id}`, run: () => workspace.runScenario({ concept: concept.name, price_eur: concept.priceEur }),
    });
  }
  return actions;
}

function redirect(res, location) {
  res.writeHead(303, { Location: location }).end();
}

function festivalRoute(path, query, profiles) {
  const prefix = /^\/festivals\/([^/]+)/.exec(path);
  const id = prefix?.[1] ?? 'beach-please-2026';
  const profile = profiles.find((item) => item.id === id);
  if (!profile) return;
  const mount = prefix?.[0] ?? '';
  return { profile, profiles, base: mount + '/', path: path.slice(mount.length) || '/', query };
}

function showPage(route, res, workspace) {
  if (route.path === '/') return redirect(res, route.base + 'upload');
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' })
    .end(renderPage(route.path.slice(1), workspace.read(), route));
}

async function applyAction(req, res, workspace, route) {
  const { path, query } = route;
  const action = fixtureActions(workspace).get(path);
  if (!action) return res.writeHead(404).end('Action not found');
  if (query !== action.query) {
    return res.writeHead(409).end('Workspace changed. Go back and reload the screen to try again.');
  }
  const screen = path.split('/')[1];
  try {
    await action.run(req);
    redirect(res, route.base + screen);
  } catch (error) {
    const problem = error instanceof FormError || error instanceof CampaignError ? error : new FormError('The fixture service is unavailable. Try again.', 503);
    res.writeHead(problem.status, { 'Content-Type': 'text/html; charset=utf-8' })
      .end(renderPage(screen, workspace.read(), route, { error: problem.message, ...problem.details }));
  }
}

function publicPage(path, res, fixtures) {
  const asset = assets.get(path);
  if (asset) {
    return res.writeHead(200, { 'Content-Type': asset.type }).end(asset.body);
  }
  if (!path.startsWith('/c/')) return res.writeHead(404).end('Page not found');
  const offer = fixtures.publicCampaign(path.slice(3));
  if (!offer) return res.writeHead(404).end('Campaign not found');
  return res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }).end(renderPublicCampaign(offer));
}

export function createDemoServer({ accounts, clock = () => new Date(), execute, campaignsFor, origin }) {
  const profiles = festivalProfiles();
  const fixtures = fixtureCampaigns(clock);
  const authenticate = organizerWorkspaces(accounts, (id) =>
    createWorkspace({ id, clock, execute, campaigns: campaignsFor ? campaignsFor(id) : fixtures }));
  return createServer((req, res) => {
    const [path, query] = req.url.split('?');
    res.setHeader('Cache-Control', 'no-store');
    const route = festivalRoute(path, query, profiles);
    if (!route) return res.writeHead(404).end('Festival profile not found');
    if (req.method === 'GET' && !organizerPages.has(route.path)) {
      return publicPage(path, res, fixtures);
    }
    const workspace = authenticate(req.headers.authorization, route.profile.id);
    if (!workspace) {
      return res.writeHead(401, { 'WWW-Authenticate': 'Basic realm="Organizer workspace", charset="UTF-8"' })
        .end('Sign in to your organizer workspace.');
    }
    if (req.method === 'GET') return showPage(route, res, workspace);
    if (req.method !== 'POST') return res.writeHead(405, { Allow: 'GET, POST' }).end();
    if (req.headers.origin !== (origin ?? `http://${req.headers.host}`)) {
      return res.writeHead(403).end('Submit the form from the organizer workspace.');
    }
    return applyAction(req, res, workspace, route);
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const server = createDemoServer(serverOptions(process.env));
  server.listen(Number(process.argv[2] ?? 4173), '127.0.0.1', () => {
    console.log(`Organizer demo running at http://127.0.0.1:${server.address().port}`);
  });
}
