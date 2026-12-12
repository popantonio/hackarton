import { randomUUID } from 'node:crypto';
import { CampaignError, fixtureCampaigns } from './campaigns.mjs';
import { seedDemo, simulate } from './pipeline.mjs';

export const concepts = [
  { id: 'open-air', name: 'Open Air Sessions', priceEur: 35 },
  { id: 'after-hours', name: 'After Hours', priceEur: 48 },
];

export function offerName({ headliner, concept }) {
  return [headliner, concept].filter(Boolean).join(' · ');
}

let seed;

export function createWorkspace(now = () => new Date(), execute = simulate, campaigns) {
  const clock = now instanceof Date ? () => now : now;
  const service = campaigns ?? fixtureCampaigns(clock);
  seed ??= seedDemo();
  const samples = [
    { id: 'comments', name: 'Festival comments', sourceType: 'comment', ...seed.comments },
    { id: 'chat', name: 'Livestream chat', sourceType: 'livestream_chat', ...seed.chat },
  ];
  let upload = samples[0];
  let scenario = {
    id: seed.report.run_id, offer: seed.report.scenario, upload,
    status: seed.report.status, report: seed.report,
  };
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
    if (campaign?.run_id === scenario.id) return;
    const approved = scenario;
    const deadline = new Date(clock());
    deadline.setUTCDate(deadline.getUTCDate() + 7);
    const request = { run_id: approved.id, scenario: approved.report.scenario, target: 120, deadline: deadline.toISOString() };
    await save(async () => ({ ...await service.createDraft(request), uploadName: approved.upload.name }));
    emailPreview = null;
  }

  async function publish() {
    if (!campaign) throw new CampaignError('Approve a completed scenario first.');
    if (campaign.status !== 'draft') return;
    const draft = campaign;
    await save(async () => ({ ...await service.publish(draft), uploadName: draft.uploadName }));
  }

  function runScenario(offer) {
    const run = { id: randomUUID(), offer, upload, status: 'pending' };
    scenario = run;
    execute(run.id, offer, run.upload.panel).then((report) => {
      run.report = report;
      run.status = report.status;
    }).catch(() => { run.status = 'failed'; });
  }

  return {
    runScenario, approveDraft, publish,
    publicCampaign: (slug) => service.publicCampaign?.(slug),
    read: () => ({ samples, upload, scenario, campaign, emailPreview, publicLink: service.publicLink }),
    loadUpload(sample) {
      upload = sample;
    },
    previewEmail() {
      emailPreview = {
        subject: `Confirm your reservation for ${offerName(campaign.scenario)}`,
        body: 'Your reservation is free. This sample email stays in the organizer workspace.',
      };
    },
  };
}
