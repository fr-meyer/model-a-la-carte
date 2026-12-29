# Pricing validity

Pass the actual capture time to `pricing-import --captured-at` when importing a saved file. Use an ISO timestamp with seconds and a timezone, such as `2026-07-01T14:00:00+02:00`. The default is the import time. A row's `captured_at` takes precedence.

Each recommendation compares captures by UTC instant at one `price_as_of` time. The latest capture at or before that time wins. A tie favors the last import. Future or malformed captures remain visible as diagnostics when no valid timestamp exists. Recorded reports preserve the original assessment.

| `price_validity` | What the ranking uses |
| --- | --- |
| `current` | A recent USD price. After a promotion ends, both regular token prices must be present to use the `regular` basis. |
| `promo_active` | Promotional rates with more than seven days left. |
| `promo_expiring` | Promotional rates with seven days or less left. Rerun by expiry. |
| `stale` | No price credit from snapshots aged 30 days or more, or expired offers without a complete regular pair. |
| `unknown` | No price credit from ambiguous capture or expiry times, unsupported currencies or invalid amounts. |

A date-only `promo_end` includes the full UTC day. An explicit timestamp ends the offer at that instant. The 30-day and seven-day thresholds are advisory defaults for ranking. Raw source monitoring has its own freshness settings.

Check `price_checked_at`, `price_basis`, `promo_status` and `rerun_trigger` in the recommendation before acting. Refresh aggregator estimates against the billed route. When usable evidence supplies the cost score, the picker skips registry price penalties. Otherwise the registry prior remains advisory. An expired promotional seed earns zero cost credit until usable evidence replaces it.
