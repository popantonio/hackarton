import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { pathToFileURL } from 'node:url';
import { concepts, createWorkspace } from './fixtures.mjs';
import { FormError, submitScenario, uploadFile } from './forms.mjs';
import { campaignApi, CampaignError } from './campaigns.mjs';
import { renderPage, renderPublicCampaign } from './pages.mjs';

const stylesheet = readFileSync(new URL('./style.css', import.meta.url), 'utf8');

function fixtureActions(workspace) {
  const { upload, scenario, campaign, samples } = workspace.read();
  const actions = new Map([
    ['/upload/file', { run: (req) => uploadFile(req, workspace) }],
    ['/scenario/run', { query: `upload=${upload.id}`, run: (req) => submitScenario(req, workspace, upload.id) }],
    ['/campaign/draft', { query: `run=${scenario.id}`, run: () => workspace.approveDraft() }],
  ]);
  if (campaign) {
    actions.set('/campaign/publish', { query: `id=${campaign.id}`, run: () => workspace.publish() });
    actions.set('/campaign/email-preview', { query: `run=${campaign.scenario.id}`, run: () => workspace.previewEmail() });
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

function showPage(path, res, workspace) {
  if (path === '/') return redirect(res, '/upload');
  if (path === '/style.css') {
    return res.writeHead(200, { 'Content-Type': 'text/css; charset=utf-8' }).end(stylesheet);
  }
  if (path.startsWith('/c/')) {
    const offer = workspace.publicCampaign(path.slice(3));
    if (!offer) return res.writeHead(404).end('Campaign not found');
    return res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }).end(renderPublicCampaign(offer));
  }
  if (!['/upload', '/scenario', '/report', '/campaign'].includes(path)) {
    return res.writeHead(404).end('Page not found');
  }
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' })
    .end(renderPage(path.slice(1), workspace.read()));
}

async function applyAction(req, res, workspace) {
  const origin = req.headers.origin;
  if (origin && origin !== `http://${req.headers.host}`) {
    return res.writeHead(403).end('Only local workspace actions are allowed');
  }
  const [path, query] = req.url.split('?');
  const action = fixtureActions(workspace).get(path);
  if (!action) return res.writeHead(404).end('Action not found');
  if (query !== action.query) {
    return res.writeHead(409).end('Workspace changed. Go back and reload the screen to try again.');
  }
  const destination = path.slice(0, path.lastIndexOf('/'));
  try {
    await action.run(req);
    redirect(res, destination);
  } catch (error) {
    const problem = error instanceof FormError || error instanceof CampaignError ? error : new FormError('The fixture service is unavailable. Try again.', 503);
    res.writeHead(problem.status, { 'Content-Type': 'text/html; charset=utf-8' })
      .end(renderPage(destination.slice(1), workspace.read(), { error: problem.message, ...problem.details }));
  }
}

export function createDemoServer(workspace = createWorkspace()) {
  return createServer((req, res) => {
    const path = req.url.split('?')[0];
    res.setHeader('Cache-Control', 'no-store');
    if (req.method === 'GET') return showPage(path, res, workspace);
    if (req.method === 'POST') return applyAction(req, res, workspace);
    res.writeHead(405, { Allow: 'GET, POST' }).end();
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const campaigns = process.env.HACKARTON_CAMPAIGN_API ? campaignApi(
    process.env.HACKARTON_CAMPAIGN_API, process.env.HACKARTON_PUBLIC_URL ?? 'http://localhost:4200',
  ) : undefined;
  const server = createDemoServer(createWorkspace(undefined, undefined, campaigns));
  server.listen(Number(process.argv[2] ?? 4173), '127.0.0.1', () => {
    console.log(`Organizer demo running at http://127.0.0.1:${server.address().port}`);
  });
}
