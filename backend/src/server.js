import { loadConfig } from './config.js';
import { createPool } from './db.js';
import { createApp } from './app.js';

const config = loadConfig();
if (!config.databaseUrl) {
  console.error('DATABASE_URL is not set. Copy .env.example to .env and fill it in.');
  process.exit(1);
}

const pool = createPool(config);
try {
  await pool.query('SELECT 1');
} catch (e) {
  console.error(`Cannot connect to the database: ${e.message}\nCheck DATABASE_URL and that MySQL is running.`);
  process.exit(1);
}

const server = createApp({ pool, config }).listen(config.port, () => {
  console.log(`Urban Green API listening on http://localhost:${config.port}/api`);
  if (!config.adminApiKey) console.log('Note: ADMIN_API_KEY is empty, so the PATCH endpoint is disabled.');
});

const shutdown = (sig) => {
  console.log(`${sig} received, shutting down`);
  server.close(async () => { await pool.end(); process.exit(0); });
  setTimeout(() => process.exit(1), 10_000).unref();
};
process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
