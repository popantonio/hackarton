import { serverOptions } from '../access.mjs';
import { createDemoServer } from '../server.mjs';

const start = new Date(process.argv[2]);
const server = createDemoServer({ ...serverOptions(process.env), clock: () => start });
server.listen(0, '127.0.0.1', () => {
  console.log(`http://127.0.0.1:${server.address().port}`);
});
