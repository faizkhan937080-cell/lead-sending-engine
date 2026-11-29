"""Short DB sessions (X7). One job: `with session(connect_fn, tenant) as conn:` = one transaction."""
from db.connection import set_tenant_context


class session:
    def __init__(self, connect_fn, tenant_id):
        self.connect_fn, self.tenant_id = connect_fn, tenant_id

    def __enter__(self):
        self.cm = self.connect_fn()
        self.conn = self.cm.__enter__()
        self.tx = self.conn.transaction()
        self.tx.__enter__()
        set_tenant_context(self.conn, self.tenant_id)
        return self.conn

    def __exit__(self, *exc):
        try:
            self.tx.__exit__(*exc)
        finally:
            self.cm.__exit__(*exc)
        return False
