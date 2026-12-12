import { randomUUID } from 'node:crypto';
import { CampaignError } from './campaigns.mjs';
import { listProfiles, seedDemo, simulate } from './pipeline.mjs';

export const concepts = [
  { id: 'open-air', name: 'Open Air Sessions', priceEur: 35 },
  { id: 'after-hours', name: 'After Hours', priceEur: 48 },
];

export function offerName({ headliner, concept }) {
  return [headliner, concept].filter(Boolean).join(' · ');
}

let seed;
let festivals;

export function createWorkspace({ id, clock, execute = simulate, campaigns }) {
  seed ??= seedDemo();
  festivals ??= listProfiles();
  const samples = [
    { id: 'comments', name: 'Festival comments', sourceType: 'comment', ...seed.comments },
    { id: 'chat', name: 'Livestream chat', sourceType: 'livestream_chat', ...seed.chat },
  ];
  // Each festival keeps its own active upload and latest run, so switching never mixes them.
  const byFestival = new Map(festivals.map((profile) => {
    const report = { ...seed.report, run_id: randomUUID() };
    return [profile.id, { upload: samples[0], comparison: null,
      scenario: { id: report.run_id, offer: report.scenario, upload: samples[0], status: report.status, report } }];
  }));
  let profile = festivals[0];
  const current = () => byFestival.get(profile.id);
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
    const { scenario } = current();
    if (scenario.status !== 'completed') throw new CampaignError('Only a completed scenario can be approved.');
    if (campaign?.run_id === scenario.id) return;
    const approved = scenario;
    const deadline = new Date(clock());
    deadline.setUTCDate(deadline.getUTCDate() + 7);
    // Campaigns snapshot the offer itself; the announcement draft stays in the organizer workspace.
    const { headliner, concept, price_eur } = approved.report.scenario;
    const request = { run_id: approved.id, scenario: { headliner, concept, price_eur }, target: 120, deadline: deadline.toISOString() };
    await save(async () => ({ ...await campaigns.createDraft(request), uploadName: approved.upload.name }));
    emailPreview = null;
  }

  async function publish() {
    if (!campaign) throw new CampaignError('Approve a completed scenario first.');
    if (campaign.status !== 'draft') return;
    const draft = campaign;
    await save(async () => ({ ...await campaigns.publish(draft), uploadName: draft.uploadName }));
  }

  function runScenario(offer) {
    const state = current();
    const run = { id: randomUUID(), offer, upload: state.upload, profile, status: 'pending' };
    state.scenario = run;
    execute(run.id, offer, run.upload.panel, profile.id).then((report) => {
      run.report = report;
      run.status = report.status;
    }).catch(() => { run.status = 'failed'; });
  }

  // Every draft runs on the same panel with the same model seed, so differences come from the drafts.
  function runComparison(drafts) {
    const state = current();
    const comparison = { id: randomUUID(), upload: state.upload, profile, status: 'pending',
      drafts: drafts.map((draft) => ({ ...draft, status: 'pending' })) };
    state.comparison = comparison;
    Promise.all(comparison.drafts.map((draft) => execute(randomUUID(), draft.offer, comparison.upload.panel, profile.id)
      .then((report) => { draft.report = report; draft.status = report.status; })
      .catch(() => { draft.status = 'failed'; })))
      .then(() => {
        comparison.status = comparison.drafts.every((draft) => draft.status === 'completed') ? 'completed' : 'failed';
      });
  }

  return {
    runScenario, runComparison, approveDraft, publish,
    read: () => ({ workspaceName: id === 'demo' ? 'Fieldwork Festival' : id, profile, festivals,
      samples, ...current(), campaign, emailPreview, publicLink: campaigns.publicLink }),
    loadUpload(sample) {
      current().upload = sample;
    },
    selectProfile(profileId) {
      profile = festivals.find((item) => item.id === profileId) ?? profile;
    },
    previewEmail() {
      emailPreview = {
        subject: `Confirm your reservation for ${offerName(campaign.scenario)}`,
        body: 'Your reservation is free. This sample email stays in the organizer workspace.',
      };
    },
  };
}
