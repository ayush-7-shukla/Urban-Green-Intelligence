import 'dotenv/config';

const int = (v, d) => (v === undefined || v === '' || Number.isNaN(parseInt(v, 10)) ? d : parseInt(v, 10));

export function loadConfig(env = process.env) {
  return {
    port: int(env.PORT, 4000),
    databaseUrl: env.DATABASE_URL || '',
    corsOrigins: (env.CORS_ORIGINS ?? 'http://localhost:5173,http://localhost:3000')
      .split(',').map((s) => s.trim()).filter(Boolean),
    adminApiKey: env.ADMIN_API_KEY || '',
    rateLimitPerMin: int(env.RATE_LIMIT_PER_MIN, 300),
    statementTimeoutMs: int(env.STATEMENT_TIMEOUT_MS, 15000),
    cacheTtlMs: int(env.CACHE_TTL_MS, 30000),
    trustProxy: int(env.TRUST_PROXY, 0),
    maxZones: 5000,
  };
}
