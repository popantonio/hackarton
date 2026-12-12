import { randomUUID } from 'node:crypto';

export class CampaignError extends Error {
  constructor(message, status = 409) {
    super(message);
    this.status = status;
  }
}

export function fixtureCampaigns(clock) {
  const published = new Map();
  return {
    createDraft(request) {
      return { ...request, id: randomUUID(), price_eur: request.scenario.price_eur,
        status: 'draft', public_slug: null };
    },
    publish(draft) {
      if (clock() >= new Date(draft.deadline)) throw new CampaignError('The reservation deadline has passed.');
      const slug = randomUUID();
      const { headliner, concept } = draft.scenario;
      published.set(slug, { headliner, concept, price_eur: draft.price_eur,
        target: draft.target, deadline: draft.deadline });
      return { ...draft, status: 'published', public_slug: slug };
    },
    publicCampaign: (slug) => published.get(slug),
    publicLink: (slug) => `/c/${encodeURIComponent(slug)}`,
  };
}

export function campaignApi(apiOrigin, publicOrigin, token) {
  if (typeof token !== 'string' || !/^[A-Za-z0-9_-]{32,}$/.test(token)) {
    throw new Error('Each connected workspace needs a campaign API key of at least 32 URL-safe characters.');
  }
  async function post(path, body) {
    const response = await fetch(new URL(path, apiOrigin), {
      method: 'POST', redirect: 'error',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify(body), signal: AbortSignal.timeout(10000),
    });
    if (response.status === 409) throw new CampaignError('This campaign can no longer be published.');
    if (!response.ok) throw new CampaignError('The campaign service could not save this change.', 502);
    return response.json();
  }
  return {
    createDraft: (request) => post('/api/campaigns', request),
    publish: (draft) => post(`/api/campaigns/${encodeURIComponent(draft.id)}/publish`),
    publicLink: (slug) => new URL(`/c/${encodeURIComponent(slug)}`, publicOrigin).href,
  };
}
