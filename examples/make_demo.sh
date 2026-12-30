#!/usr/bin/env bash
# Creates a small repository whose last commit makes one function slow, among harmless edits.
#   examples/make_demo.sh demo && cd demo && perfculprit compare
set -euo pipefail

target="${1:?usage: make_demo.sh NEW_DIRECTORY}"
[[ -e "$target" ]] && { echo "$target already exists" >&2; exit 1; }
mkdir -p "$target/shop" "$target/benchmarks"
cd "$target"

commit() {
  git add -A
  git -c user.name=demo -c user.email=demo@example.com -c commit.gpgsign=false commit -q -m "$1"
}

git init -q -b main
touch shop/__init__.py
cat >shop/orders.py <<'PY'
"""Order helpers."""


def unique_customers(orders):
    seen = set()
    result = []
    for order in orders:
        if order["customer"] not in seen:
            seen.add(order["customer"])
            result.append(order["customer"])
    return result


def total(orders):
    return sum(o["price"] for o in orders)
PY
cat >benchmarks/bench_orders.py <<'PY'
from shop.orders import total, unique_customers

ORDERS = [{"customer": f"c{i % 1500}", "price": i} for i in range(3000)]


def bench_unique():
    return unique_customers(ORDERS)


def bench_total():
    return total(ORDERS)
PY
commit "Add order helpers"

cat >shop/orders.py <<'PY'
"""Order helpers used by the shop."""


def unique_customers(orders):
    """Return customers in first-seen order."""
    result = []
    for order in orders:
        if order["customer"] not in result:
            result.append(order["customer"])
    return result


def total(orders):
    """Sum of all prices."""
    return sum(order["price"] for order in orders)
PY
commit "Simplify order helpers

Co-Authored-By: Claude <noreply@anthropic.com>"
echo "created $target; run 'perfculprit compare' in it"
