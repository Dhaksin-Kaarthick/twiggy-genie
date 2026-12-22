# Database Integrity & Hygiene Verification

Executed directly against PostgreSQL 16 (`twiggy-genie-db`) **after** all Layer 1, Layer 2, and Layer 3 adversarial tests completed and cleaned up:

- `restaurants`: **`120`** rows (authoritative `R001`–`R120`, 9 closed preserved with `is_open=false`).
- `dishes`: **`3,000`** rows (authoritative `D0001`–`D3000`, 768 `jain_friendly=true`).
- `users WHERE email LIKE 'audit_%'`: **`0`** leftover audit records.
- **Data integrity tests verified:**
  - `UNIQUE(orders.confirmation_id)` + `SELECT ... FOR UPDATE` held under simultaneous race (`T45` -> `[201, 409]`, `1` row).
  - `ON DELETE CASCADE` cleaned deleted menu items from active carts (`T96` -> `EMPTY_CART`).
  - Live `Dish.price` read at preview time (`T66` -> `310`, not stale cached price).
  - Point-in-time snapshots preserved on `order_items` and `orders.delivery_address_snapshot`.
- **Integrity defect found:** `T79` — `carts`/`cart_items` lacks `with_for_update()` or `ON CONFLICT DO UPDATE`, allowing concurrent `add_to_cart` on the same empty cart to throw `IntegrityError` (`HTTP 500`) and lose an update.
- **Historical reports untouched:** `reports/eval_local.json`, `reports/eval_gemini.json`, `reports/eval_comparison.json`, and `reports/ingestion_report.json` were NOT modified during this audit.
- **Dataset untouched:** `/home/siddharth_s/Downloads/Dhaksin/Project /dataset` files remain unmodified and gitignored.
