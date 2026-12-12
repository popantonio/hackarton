import { randomUUID } from 'node:crypto';
import { seedDemo, simulate } from './pipeline.mjs';

export const concepts = [
  { id: 'open-air', name: 'Open Air Sessions', priceEur: 35 },
  { id: 'after-hours', name: 'After Hours', priceEur: 48 },
];

export function offerName({ headliner, concept }) {
  return [headliner, concept].filter(Boolean).join(' · ');
}

let seed;

export function createWorkspace(now = new Date(), execute = simulate) {
  seed ??= seedDemo();
  const samples = [
    { id: 'comments', name: 'Festival comments', sourceType: 'comment', report: seed.comments },
    { id: 'chat', name: 'Livestream chat', sourceType: 'livestream_chat', report: seed.chat },
  ];
  const deadline = new Date(now);
  deadline.setUTCDate(deadline.getUTCDate() + 7);
  let upload = samples[0];
  let scenario = {
    id: seed.report.run_id, offer: seed.report.scenario, upload,
    status: seed.report.status, report: seed.report,
  };
  let campaign = { scenario, deadline, target: 120, status: 'Private draft' };
  let emailPreview = null;

  function runScenario(offer) {
    const run = { id: randomUUID(), offer, upload, status: 'pending' };
    scenario = run;
    execute(run.id, offer).then((report) => {
      run.report = report;
      run.status = report.status;
    }).catch(() => { run.status = 'failed'; });
  }

  return {
    runScenario,
    read: () => ({ samples, upload, scenario, campaign, emailPreview }),
    loadUpload(sample) { upload = sample; },
    approveDraft() {
      campaign = { ...campaign, scenario };
      emailPreview = null;
    },
    previewEmail() {
      emailPreview = {
        subject: `Confirm your reservation for ${offerName(campaign.scenario.offer)}`,
        body: 'Your reservation is free. In a published campaign, this email would contain your confirmation link.',
      };
    },
  };
}
