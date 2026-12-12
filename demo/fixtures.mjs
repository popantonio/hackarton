import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { CampaignError, fixtureCampaigns } from './campaigns.mjs';

const reports = JSON.parse(readFileSync(new URL('./fixtures/scenario-reports.json', import.meta.url), 'utf8'));
export const uploads = [
  {
    id: 'comments',
    name: 'Festival comments',
    sourceType: 'comment',
    messages: [
      'An outdoor synth set would be perfect at dusk.',
      'I would come early for a local opener.',
      'Please share the last train times.',
    ],
  },
  {
    id: 'chat',
    name: 'Livestream chat',
    sourceType: 'livestream_chat',
    messages: ['Bring this duo back for a late set!', 'Would love an all-ages show.'],
  },
];

export const concepts = Object.entries(reports).map(([id, { scenario }]) => ({
  id, name: scenario.concept, priceEur: scenario.price_eur,
}));

export function offerName({ headliner, concept }) {
  return [headliner, concept].filter(Boolean).join(' · ');
}

function simulate(concept, upload) {
  const report = { ...reports[concept.id], run_id: randomUUID() };
  return { id: report.run_id, offer: report.scenario, upload, status: report.status, report };
}

export function createWorkspace(now = () => new Date(), { campaigns, run = simulate } = {}) {
  const clock = now instanceof Date ? () => now : now;
  const service = campaigns ?? fixtureCampaigns(clock);
  let upload = uploads[0];
  let scenario = run(concepts[0], upload);
  let campaign = null;
  let emailPreview = null;
  let saving = false;

  async function save(change) {
    if (saving) throw new CampaignError('A campaign change is in progress. Reload the campaign to check it.');
    saving = true;
    try {
      campaign = await change();
    } finally {
      saving = false;
    }
  }

  async function approveDraft() {
    if (scenario.status !== 'completed') throw new CampaignError('Only a completed scenario can be approved.');
    if (campaign?.scenario.id === scenario.id) return;
    const approved = scenario;
    const deadline = new Date(clock());
    deadline.setUTCDate(deadline.getUTCDate() + 7);
    const request = { scenario: { ...approved.offer, id: approved.id }, target: 120, deadline: deadline.toISOString() };
    await save(async () => ({ ...await service.createDraft(request), uploadName: approved.upload.name }));
    emailPreview = null;
  }

  async function publish() {
    if (!campaign) throw new CampaignError('Approve a completed scenario first.');
    if (campaign.status !== 'draft') return;
    const draft = campaign;
    await save(async () => ({ ...await service.publish(draft), uploadName: draft.uploadName }));
  }

  return {
    approveDraft, publish,
    publicCampaign: (slug) => service.publicCampaign?.(slug),
    read: () => ({ upload, scenario, campaign, emailPreview, publicLink: service.publicLink }),
    loadUpload(sample) {
      upload = sample;
    },
    runScenario(concept) {
      scenario = run(concept, upload);
    },
    previewEmail() {
      emailPreview = {
        subject: `Confirm your reservation for ${offerName(campaign.scenario)}`,
        body: 'Your reservation is free. This sample email stays in the organizer workspace.',
      };
    },
  };
}
