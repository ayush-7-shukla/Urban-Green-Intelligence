# Historical analysis preparation

- Accepted Landsat rows included before cutoff: 183,271; acquisition-region summary rows: 566; distinct acquisitions: 116.
- Range: 2018-01-03 05:18:35.645000+00:00 to 2026-05-17 05:17:34.218000+00:00 UTC, exclusive cutoff 2026-05-25T00:00:00+00:00.
- Summary metrics are first aggregated within each region/acquisition; monthly, annual and seasonal mean/median metrics give acquisitions equal weight. Coverage is accepted unique grid cells / 400. Missing periods are not imputed.
- Historic LST observations are intermittent, accepted clear-sky Landsat daytime surface temperatures, not continuous daily or daily-max air temperatures. Test date cutoff came only from split-manifest date metadata; test target values were not read.
