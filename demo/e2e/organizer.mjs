import { campaignApi } from '../campaigns.mjs';
import { createWorkspace } from '../fixtures.mjs';
import { createDemoServer } from '../server.mjs';

const [fanOrigin, start] = process.argv.slice(2);
const campaigns = campaignApi(fanOrigin, fanOrigin);
const server = createDemoServer(createWorkspace(new Date(start), undefined, campaigns));
server.listen(0, '127.0.0.1', () => {
  console.log(`http://127.0.0.1:${server.address().port}`);
});
