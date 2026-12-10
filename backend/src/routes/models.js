import { Router } from 'express';
import { ah, HttpError } from '../http.js';

export function modelsRouter({ pool }) {
  const r = Router();

  r.get('/', ah(async (req, res) => {
    const { rows } = await pool.query(
  `SELECT model_run_id, task, model_name, feature_set, is_active, trained_at, train_years,
          CAST(
            JSON_UNQUOTE(
              JSON_EXTRACT(metrics, '$.future_year_holdout.f1_macro')
            ) AS DECIMAL(10,6)
          ) AS holdout_f1_macro
     FROM model_runs
     ORDER BY trained_at DESC
     LIMIT 50`
);
    res.json({ data: rows.map((m) => ({ ...m, holdout_f1_macro: m.holdout_f1_macro === null ? null : Number(m.holdout_f1_macro) })),
               meta: { count: rows.length } });
  }));

  // The model behind the dashboard's predictions: how it was trained, how well it does, what it relies on
  r.get('/active', ah(async (req, res) => {
    const m = await pool.query(
      `SELECT model_run_id, task, model_name, feature_set, features, hyperparameters, label_scheme, metrics,
              cv_scheme, train_years, trained_at
         FROM model_runs WHERE is_active AND task = 'heat_risk_classification' LIMIT 1`);
    if (!m.rowCount) throw new HttpError(404, 'no_active_model', 'No active model. Run the ML pipeline and load_to_db.py.');
    const imp = await pool.query(
      `SELECT feature, importance FROM feature_importances WHERE model_run_id = $1 ORDER BY importance DESC`,
      [m.rows[0].model_run_id]);
    res.json({ data: { ...m.rows[0], feature_importance: imp.rows },
               meta: { note: 'Quote future_year_holdout / leave_one_year_out for accuracy; they are the conservative scores.' } });
  }));

  return r;
}
