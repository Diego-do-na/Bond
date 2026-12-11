"""Bond v2 product layer: workspace state on top of the v1 runs (docs/spec-v2.md).

`bond.product.tables` declares every v2 ORM table on `bond.core.storage.Base`;
`storage.init_db()` imports it so `create_all` always creates them.
"""
