// Local examples until the fan-data, simulation and reservations contracts land.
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

export const concepts = [
  { id: 'open-air', name: 'Open Air Sessions', priceEur: 35 },
  { id: 'after-hours', name: 'After Hours', priceEur: 48 },
];

function simulate(concept, upload) {
  return { id: `${concept.id}-${upload.id}`, concept, upload, status: 'Completed' };
}

function privateDraft(scenario, deadline) {
  return { scenario, deadline, target: 120, status: 'Private draft' };
}

export function createWorkspace(now = new Date()) {
  const deadline = new Date(now);
  deadline.setUTCDate(deadline.getUTCDate() + 7);
  let upload = uploads[0];
  let scenario = simulate(concepts[0], upload);
  let campaign = privateDraft(scenario, deadline);
  let emailPreview = null;

  return {
    read: () => ({ upload, scenario, campaign, emailPreview }),
    loadUpload(sample) {
      upload = sample;
    },
    runScenario(concept) {
      scenario = simulate(concept, upload);
    },
    approveDraft() {
      campaign = privateDraft(scenario, deadline);
      emailPreview = null;
    },
    previewEmail() {
      emailPreview = {
        subject: `Confirm your reservation for ${campaign.scenario.concept.name}`,
        body: 'Your reservation is free. In a published campaign, this email would contain your confirmation link.',
      };
    },
  };
}
