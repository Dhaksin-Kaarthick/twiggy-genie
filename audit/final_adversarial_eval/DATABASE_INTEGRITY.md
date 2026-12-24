# Twiggy Genie — Database Integrity Audit

**Date:** 2026-12-24  
**Database Audited:** Isolated local Docker PostgreSQL (`twiggy-genie-db`, `localhost:5432/twiggy_genie`)  
**Production Supabase Touched:** **No** *(read-only/local-only constraint strictly observed)*  
**Alembic Revision:** `b2c3d4e5f6a7` (chain: `9660475562a0` → `a1b2c3d4e5f6` → `b2c3d4e5f6a7`)

---

## Baseline vs After-Cleanup Row Counts

| Table | Baseline | After Adversarial Suite & Cleanup | Delta |
|---|---:|---:|---:|
| `restaurants` | `120` | `120` | `0` |
| `dishes` | `3,000` | `3,000` | `0` |
| `users` | `144` | `144` | `0` |
| `orders` | `69` | `69` | `0` |
| `checkouts` | `21` | `21` | `0` |
| `carts` | `42` | `42` | `0` |
| `cart_items` | `38` | `38` | `0` |
| `order_confirmations` | `114` | `114` | `0` |
| `group_orders` | `0` | `0` | `0` |

`db_restored_clean: true` — zero synthetic `adveval_*` users or restaurants left behind.

## Read-Only SQL Integrity Checks (All Passed)

| Check | Count | Expected |
|---|---:|---:|
| `restaurants` | `120` | `120` |
| `dishes` | `3,000` | `3,000` |
| `closed_restaurants` | `9` | `9` |
| `orphan_cart_items` | `0` | `0` |
| `orphan_order_items` | `0` | `0` |
| `orphan_order_checkout` | `0` | `0` |
| `orphan_dishes_rest` | `0` | `0` |
| `orphan_group_items` | `0` | `0` |
| `neg_or_zero_dish_price` | `0` | `0` |
| `neg_or_zero_dish_prep` | `0` | `0` |
| `invalid_veg_type` | `0` | `0` |
| `invalid_spice_level` (`<0` or `>5`) | `0` | `0` |
| `neg_or_zero_order_total` | `0` | `0` |
| `dup_confirm_ids` | `0` | `0` |
| `dup_order_conf_rest` | `0` | `0` |
| `billing_mismatch_orders` (`total <> subtotal + delivery_fee + tax`) | `0` | `0` |
| `billing_mismatch_checkouts` (`total <> subtotal + delivery_fee + tax`) | `0` | `0` |
| `leaked_adveval_users` | `0` | `0` |

## PostgreSQL Constraint Verification (`46` inspected constraints)

Key database-level invariants verified in `pg_constraint`:
- `dishes`: `ck_dishes_prep_positive` *(actively caught `prep_minutes=0` during test setup!)*, `ck_dishes_price_positive`, `ck_dishes_rating`, `ck_dishes_spice_level`, `ck_dishes_veg_type`, FK `restaurant_id`.
- `cart_items`: `uq_cart_items_cart_dish`, `ck_cart_items_quantity`, `ck_cart_items_unit_price`.
- `orders`: `ck_orders_status`, `uq_orders_confirmation_restaurant`, FKs to `addresses`, `checkouts`, `order_confirmations`, `restaurants`, `users`.
- `checkouts`: `ck_checkouts_restaurant_count`, `ck_checkouts_status`, `uq_checkouts_confirmation_id`.
- `group_orders` / `group_participants` / `group_cart_items`: `uq_group_orders_invite_token`, `ck_group_orders_status`, `ck_group_participants_diet`, `uq_group_participants_group_user`, `uq_group_participants_guest_hash`, `uq_group_cart_items_grp_part_dish`, `ck_group_cart_items_quantity`, `ck_group_cart_items_unit_price`.

## Schema Gaps Noted

1. **No `modifiers` / `addons` table** (`TASK4`) — optional/default dish modifiers cannot be stored or checked for allergens.
2. **Integer INR columns** (`price`, `subtotal`, `delivery_fee`, `tax`, `total_amount`) — no paise/decimal precision (`TASK5`).
3. **Production Supabase migration state:** Not re-probed during this zero-production-touch audit; verify Supabase `alembic_version` equals `b2c3d4e5f6a7` before production multi-restaurant or group-ordering launches.
