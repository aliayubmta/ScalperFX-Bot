import 'dotenv/config';
import { startGateway } from './backend/gateway.ts';

startGateway().catch((err) => {
  console.error('Fatal server startup error:', err);
  process.exit(1);
});
