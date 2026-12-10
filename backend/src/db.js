import mysql from 'mysql2/promise';

/**
 * Creates a MySQL connection pool.
 * Supports both PostgreSQL-style ($1, $2) and
 * MySQL-style (?) placeholders.
 */
export function createPool(cfg) {
  const url = new URL(cfg.databaseUrl);

  const mysqlPool = mysql.createPool({
    host: url.hostname || 'localhost',
    port: Number(url.port || 3306),
    user: decodeURIComponent(url.username),
    password: decodeURIComponent(url.password),
    database: url.pathname.replace(/^\//, ''),
    waitForConnections: true,
    connectionLimit: 10,
    queueLimit: 0,
    connectTimeout: 10000,
    decimalNumbers: true
  });

  return {
    async query(sql, params = []) {

      let mysqlSql = sql;
      let values = params;

      // Convert PostgreSQL placeholders ($1, $2) to MySQL placeholders (?).
      if (/\$\d+/.test(sql)) {
        values = [];

        mysqlSql = sql.replace(/\$(\d+)/g, (_, number) => {
          const index = Number(number) - 1;

          if (index < 0 || index >= params.length) {
            throw new Error(`Missing SQL parameter for $${number}`);
          }

          values.push(params[index]);
          return '?';
        });
      }

      // Execute query with correctly bound parameters.
      const [rows] = await mysqlPool.execute(mysqlSql, values);

      return {
        rows: Array.isArray(rows) ? rows : [],
        rowCount: Array.isArray(rows) ? rows.length : rows.affectedRows,
        insertId: rows.insertId
      };
    },

    async end() {
      await mysqlPool.end();
    }
  };
}

/** Tiny time-based memo for rarely-changing lookups. */
export function makeMemo(ttlMs) {
  const store = new Map();

  return async (key, fn) => {
    if (ttlMs <= 0) return fn();

    const hit = store.get(key);

    if (hit && hit.exp > Date.now()) {
      return hit.val;
    }

    const val = await fn();

    store.set(key, {
      val,
      exp: Date.now() + ttlMs
    });

    return val;
  };
}