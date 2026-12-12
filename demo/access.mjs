import { createHash, randomBytes } from 'node:crypto';
import { campaignApi } from './campaigns.mjs';

function digest(value) {
  return createHash('sha256').update(value).digest('hex');
}

function setting(env, name) {
  try {
    const config = JSON.parse(env[name]);
    if (Object.prototype.toString.call(config) === '[object Object]') return config;
  } catch {
    // Keep credential values out of parser diagnostics.
  }
  throw new Error(`Set ${name} to a JSON object.`);
}

function nonBlank(value) {
  return typeof value === 'string' && value.trim().length > 0;
}

function organizerCredential([name, account]) {
  const { workspace, password } = account ?? {};
  if (!/^[^:\x00-\x1f\x7f]+$/u.test(name)) throw new Error('Invalid organizer username.');
  if (![workspace, password].every(nonBlank)) {
    throw new Error('Each organizer needs a workspace and password.');
  }
  const basic = Buffer.from(`${name}:${password}`).toString('base64');
  return [digest(basic), workspace];
}

export function organizerWorkspaces(accounts, create) {
  const credentials = new Map(Object.entries(accounts).map(organizerCredential));
  const workspaces = new Map();
  return (authorization = '', profileId) => {
    const basic = /^Basic ([a-z0-9+/]+=*)$/i.exec(authorization);
    if (!basic) return;
    const id = credentials.get(digest(basic[1]));
    if (!id) return;
    const key = JSON.stringify([id, profileId]);
    if (!workspaces.has(key)) workspaces.set(key, create(id));
    return workspaces.get(key);
  };
}

function localAccount() {
  if (!process.stdout.isTTY) throw new Error('Set HACKARTON_ORGANIZERS for unattended startup.');
  const password = randomBytes(24).toString('base64url');
  console.log(`Local fixture sign-in for this run: demo / ${password}`);
  return { demo: { workspace: 'demo', password } };
}

export function serverOptions(env) {
  const accounts = env.HACKARTON_ORGANIZERS === undefined && !env.HACKARTON_CAMPAIGN_API
    ? localAccount() : setting(env, 'HACKARTON_ORGANIZERS');
  const options = { accounts, origin: env.HACKARTON_ORGANIZER_ORIGIN };
  if (!env.HACKARTON_CAMPAIGN_API) return options;
  const keys = new Map(Object.entries(setting(env, 'HACKARTON_CAMPAIGN_KEYS')));
  if (new Set(keys.values()).size !== keys.size) throw new Error('Each workspace needs its own campaign API key.');
  const services = new Map();
  for (const { workspace } of Object.values(accounts)) {
    services.set(workspace, campaignApi(env.HACKARTON_CAMPAIGN_API,
      env.HACKARTON_PUBLIC_URL ?? 'http://localhost:4200', keys.get(workspace)));
  }
  return { ...options, campaignsFor: (id) => services.get(id) };
}
