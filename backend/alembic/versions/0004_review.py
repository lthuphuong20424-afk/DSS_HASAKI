"""V1.2.1. Keep prior decisions and their original run IDs."""
from alembic import op

revision = "0004_review"
down_revision = "0003_v11_schema_sync"
branch_labels = depends_on = None


def upgrade():
    for sql in (
        "ALTER TABLE shortlists ADD COLUMN IF NOT EXISTS assignee_id INTEGER REFERENCES users(id)",
        "ALTER TABLE shortlists ADD COLUMN IF NOT EXISTS review_round INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE shortlist_items ADD COLUMN IF NOT EXISTS decision_version INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE shortlist_comments ADD COLUMN IF NOT EXISTS kind VARCHAR(16) NOT NULL DEFAULT 'COMMENT'",
        "ALTER TABLE shortlist_comments ADD COLUMN IF NOT EXISTS review_round INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS identity_json JSON",
        "ALTER TABLE apriori_rules ADD COLUMN IF NOT EXISTS sample_count INTEGER",
        "ALTER TABLE apriori_rules ADD COLUMN IF NOT EXISTS seller_count INTEGER",
        "ALTER TABLE decision_records ADD COLUMN IF NOT EXISTS evaluation_id INTEGER REFERENCES new_product_evaluations(id)",
        "ALTER TABLE decision_records ADD COLUMN IF NOT EXISTS scenario_id INTEGER REFERENCES what_if_scenarios(id)",
        "ALTER TABLE decision_records ALTER COLUMN product_id DROP NOT NULL",
        """DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE
        conrelid='decision_records'::regclass AND conname='ck_decision_subject') THEN
        ALTER TABLE decision_records ADD CONSTRAINT ck_decision_subject CHECK
        ((product_id IS NOT NULL AND evaluation_id IS NULL) OR
         (product_id IS NULL AND evaluation_id IS NOT NULL AND scenario_id IS NULL));
        END IF; END $$""",
        """UPDATE product_snapshots s SET identity_json=json_build_object(
         'sku',p.sku,'product_name',p.product_name,'brand_name',p.brand_name,'product_url',p.product_url,
         'category_code',s.category_code) FROM product_skus p
         WHERE s.product_id=p.product_id AND s.identity_json IS NULL""",
        """UPDATE shortlists s SET assignee_id=(SELECT a.user_id FROM audit_logs a JOIN users u
        ON u.id=a.user_id WHERE u.role='MARKETING_MANAGER' AND u.is_active AND
        a.entity_type='Shortlist' AND a.entity_id=s.id::text AND a.action='SHORTLIST_STATUS_CHANGE'
        ORDER BY a.id DESC LIMIT 1) WHERE s.assignee_id IS NULL AND s.status<>'DRAFT'""",
        """UPDATE shortlists SET assignee_id=(SELECT min(id) FROM users WHERE is_active AND role='MARKETING_MANAGER')
        WHERE status<>'DRAFT' AND assignee_id IS NULL AND (SELECT count(*) FROM users
        WHERE is_active AND role='MARKETING_MANAGER')=1""",
        """UPDATE shortlist_items i SET decision_version=(SELECT count(*) FROM decision_records d
         WHERE d.shortlist_id=i.shortlist_id AND d.product_id=i.product_id) WHERE i.decision_version=0""",
    ):
        op.execute(sql)


def downgrade():
    raise RuntimeError("Restore a verified pre-upgrade backup to preserve new decision links.")
