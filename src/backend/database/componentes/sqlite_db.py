import logging
import os
from sqlite3 import Connection as SQLite3Connection
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from backend.domain.models.base import Base

logger = logging.getLogger(__name__)

# Ensure data directory exists
DB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "finanzas.db")
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Activa el soporte de claves foráneas y restricciones referenciales en SQLite."""
    if isinstance(dbapi_connection, SQLite3Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        journal_mode = os.getenv("SQLITE_JOURNAL_MODE", "DELETE").strip().upper()
        try:
            cursor.execute(f"PRAGMA journal_mode={journal_mode}")
            if journal_mode == "WAL":
                cursor.execute("PRAGMA synchronous=NORMAL")
        except Exception as e:
            logger.warning(
                "No se pudo establecer PRAGMA journal_mode=%s (%s). Fallback automático seguro a DELETE.",
                journal_mode,
                e,
            )
            try:
                cursor.execute("PRAGMA journal_mode=DELETE")
            except Exception:
                pass
        cursor.execute("PRAGMA cache_size=-64000")
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    from backend.domain.models import categories, budgets, transactions, emergency_fund, market_cache, watchlist, copilot, guidelines, joint, backup, personal_funds, financial_cycle, fixed_commitments
    Base.metadata.create_all(bind=engine)
    try:
        with engine.connect() as conn:
            cursor = conn.exec_driver_sql("PRAGMA table_info(transactions)")
            cols = [row[1] for row in cursor.fetchall()]
            if cols and "applied_strategy_id" not in cols:
                conn.exec_driver_sql("ALTER TABLE transactions ADD COLUMN applied_strategy_id INTEGER REFERENCES applied_guideline_strategies(id) ON DELETE CASCADE")
                conn.commit()
            if cols and "joint_contribution_uuid" not in cols:
                conn.exec_driver_sql("ALTER TABLE transactions ADD COLUMN joint_contribution_uuid TEXT")
                conn.commit()
            if cols and "mobile_event_id" not in cols:
                conn.exec_driver_sql("ALTER TABLE transactions ADD COLUMN mobile_event_id TEXT")
                conn.commit()
            if cols and "receipt_filename" not in cols:
                conn.exec_driver_sql("ALTER TABLE transactions ADD COLUMN receipt_filename TEXT")
                conn.commit()
            if cols and "is_reimbursable" not in cols:
                conn.exec_driver_sql("ALTER TABLE transactions ADD COLUMN is_reimbursable BOOLEAN NOT NULL DEFAULT 0")
                conn.commit()
            if cols and "reimburses_transaction_id" not in cols:
                conn.exec_driver_sql(
                    "ALTER TABLE transactions ADD COLUMN reimburses_transaction_id INTEGER REFERENCES transactions(id) ON DELETE SET NULL"
                )
                conn.commit()
            if cols and "reimburses_mobile_event_id" not in cols:
                conn.exec_driver_sql("ALTER TABLE transactions ADD COLUMN reimburses_mobile_event_id TEXT")
                conn.commit()
            if cols and "tags" not in cols:
                conn.exec_driver_sql("ALTER TABLE transactions ADD COLUMN tags TEXT")
                conn.commit()
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_transactions_mobile_event_id ON transactions (mobile_event_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_transactions_reimburses_tx_id ON transactions (reimburses_transaction_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_transactions_reimburses_mob_evt_id ON transactions (reimburses_mobile_event_id)")

            cursor_acc = conn.exec_driver_sql("PRAGMA table_info(joint_accounts)")
            acc_cols = [row[1] for row in cursor_acc.fetchall()]
            if acc_cols and "custom_total_monthly_budget" not in acc_cols:
                conn.exec_driver_sql("ALTER TABLE joint_accounts ADD COLUMN custom_total_monthly_budget REAL DEFAULT 0.0")
                conn.commit()

            cursor_strat = conn.exec_driver_sql("PRAGMA table_info(applied_guideline_strategies)")
            strat_cols = [row[1] for row in cursor_strat.fetchall()]
            if strat_cols and "split_config" not in strat_cols:
                conn.exec_driver_sql("ALTER TABLE applied_guideline_strategies ADD COLUMN split_config TEXT")
                conn.commit()

            cursor_j_tx = conn.exec_driver_sql("PRAGMA table_info(joint_transactions)")
            j_tx_cols = [row[1] for row in cursor_j_tx.fetchall()]
            if j_tx_cols and "sinking_fund_deduction" not in j_tx_cols:
                conn.exec_driver_sql("ALTER TABLE joint_transactions ADD COLUMN sinking_fund_deduction REAL DEFAULT 0.0")
                conn.commit()
            if j_tx_cols and "paid_by" not in j_tx_cols:
                conn.exec_driver_sql("ALTER TABLE joint_transactions ADD COLUMN paid_by TEXT DEFAULT 'COMMON'")
                conn.commit()
            if j_tx_cols and "settlement_mechanism" not in j_tx_cols:
                conn.exec_driver_sql("ALTER TABLE joint_transactions ADD COLUMN settlement_mechanism TEXT DEFAULT 'COMMON_REIMBURSEMENT'")
                conn.commit()
            if j_tx_cols and "settlement_status" not in j_tx_cols:
                conn.exec_driver_sql("ALTER TABLE joint_transactions ADD COLUMN settlement_status TEXT DEFAULT 'SETTLED'")
                conn.commit()
            if j_tx_cols and "settled_at" not in j_tx_cols:
                conn.exec_driver_sql("ALTER TABLE joint_transactions ADD COLUMN settled_at TIMESTAMP")
                conn.commit()

            cursor_j_cb = conn.exec_driver_sql("PRAGMA table_info(joint_monthly_contributions)")
            j_cb_cols = [row[1] for row in cursor_j_cb.fetchall()]
            if j_cb_cols and "uuid" not in j_cb_cols:
                conn.exec_driver_sql("ALTER TABLE joint_monthly_contributions ADD COLUMN uuid TEXT")
                conn.commit()
            if j_cb_cols and "personal_transaction_id" not in j_cb_cols:
                conn.exec_driver_sql("ALTER TABLE joint_monthly_contributions ADD COLUMN personal_transaction_id INTEGER")
                conn.commit()
            if j_cb_cols and "sinking_fund_allocations" not in j_cb_cols:
                conn.exec_driver_sql("ALTER TABLE joint_monthly_contributions ADD COLUMN sinking_fund_allocations TEXT")
                conn.commit()

            cursor_sub = conn.exec_driver_sql("PRAGMA table_info(subcategories)")
            sub_cols = [row[1] for row in cursor_sub.fetchall()]
            if sub_cols and "is_fund" not in sub_cols:
                conn.exec_driver_sql("ALTER TABLE subcategories ADD COLUMN is_fund BOOLEAN NOT NULL DEFAULT 0")
                conn.commit()
            if sub_cols and "is_archived" not in sub_cols:
                conn.exec_driver_sql("ALTER TABLE subcategories ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT 0")
                conn.commit()

            cursor_pf = conn.exec_driver_sql("PRAGMA table_info(personal_fund_movements)")
            pf_cols = [row[1] for row in cursor_pf.fetchall()]
            if pf_cols and "mobile_event_id" not in pf_cols:
                conn.exec_driver_sql("ALTER TABLE personal_fund_movements ADD COLUMN mobile_event_id TEXT")
                conn.commit()
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS idx_personal_fund_movements_mobile_event_id "
                "ON personal_fund_movements (mobile_event_id)"
            )

            # Índices de alto rendimiento
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_transactions_subcategory_id ON transactions(subcategory_id)")
            conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS idx_budget_month_subcat ON monthly_budgets(month, subcategory_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_joint_transactions_account ON joint_transactions(joint_account_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_joint_transactions_settlement ON joint_transactions(settlement_status)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_joint_transactions_subcat ON joint_transactions(joint_subcategory_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_joint_transactions_fund ON joint_transactions(joint_sinking_fund_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_joint_contributions_personal_tx ON joint_monthly_contributions(personal_transaction_id)")
            conn.commit()

            conn.exec_driver_sql("""
                CREATE TABLE IF NOT EXISTS joint_sinking_fund_transfers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid VARCHAR(36) UNIQUE NOT NULL,
                    joint_account_id INTEGER DEFAULT 1 REFERENCES joint_accounts(id),
                    source_fund_id INTEGER NOT NULL REFERENCES joint_sinking_funds(id) ON DELETE CASCADE,
                    target_fund_id INTEGER NOT NULL REFERENCES joint_sinking_funds(id) ON DELETE CASCADE,
                    amount FLOAT NOT NULL,
                    date DATE NOT NULL,
                    notes VARCHAR(255),
                    created_by_profile VARCHAR(20) DEFAULT 'MEMBER_A',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT ck_joint_transfer_amount_positive CHECK (amount > 0),
                    CONSTRAINT ck_joint_transfer_diff_funds CHECK (source_fund_id != target_fund_id)
                )
            """)
            conn.commit()

            # Asegurar subcategoría de reintegros por cierre de huchas conjuntas bajo 'Ingresos Netos'
            cur_cat = conn.exec_driver_sql("SELECT id FROM categories WHERE type = 'ingreso' OR name = 'Ingresos Netos' LIMIT 1")
            row_cat = cur_cat.fetchone()
            if row_cat:
                income_cat_id = row_cat[0]
                # Si existe con el nombre antiguo 'Reintegro Hucha Conjunta', actualizar nombre
                conn.exec_driver_sql(
                    "UPDATE subcategories SET name = 'Reintegros por Cierres de Huchas Conjuntas' "
                    "WHERE name IN ('Reintegro Hucha Conjunta', 'Reintegros por cierre de huchas conjuntas') "
                    "AND category_id = ?",
                    (income_cat_id,)
                )
                # Verificar si ya existe 'Reintegros por Cierres de Huchas Conjuntas'
                cur_sub = conn.exec_driver_sql(
                    "SELECT id FROM subcategories WHERE name = 'Reintegros por Cierres de Huchas Conjuntas' AND category_id = ?",
                    (income_cat_id,)
                )
                if not cur_sub.fetchone():
                    conn.exec_driver_sql(
                        "INSERT INTO subcategories (name, category_id) VALUES ('Reintegros por Cierres de Huchas Conjuntas', ?)",
                        (income_cat_id,)
                    )
                conn.commit()

            # Asegurar huchas base de fábrica si las categorías ya están sembradas (Spec 024)
            cur_needs = conn.exec_driver_sql(
                "SELECT id FROM categories WHERE name LIKE '%Necesidades%' LIMIT 1"
            )
            row_needs = cur_needs.fetchone()
            if row_needs:
                needs_cat_id = row_needs[0]
                cur_hn = conn.exec_driver_sql(
                    "SELECT id FROM subcategories WHERE name = 'Hucha de Necesidades e Imprevistos' AND category_id = ?",
                    (needs_cat_id,),
                )
                if not cur_hn.fetchone():
                    conn.exec_driver_sql(
                        "INSERT INTO subcategories (name, category_id, is_fund) VALUES ('Hucha de Necesidades e Imprevistos', ?, 1)",
                        (needs_cat_id,),
                    )
                    conn.commit()

            cur_wants = conn.exec_driver_sql(
                "SELECT id FROM categories WHERE name LIKE '%Deseos%' LIMIT 1"
            )
            row_wants = cur_wants.fetchone()
            if row_wants:
                wants_cat_id = row_wants[0]
                for base_w_fund in ("Fondo para Viajes y Vacaciones", "Hucha de Ocio"):
                    cur_hw = conn.exec_driver_sql(
                        "SELECT id FROM subcategories WHERE name = ? AND category_id = ?",
                        (base_w_fund, wants_cat_id),
                    )
                    if not cur_hw.fetchone():
                        conn.exec_driver_sql(
                            "INSERT INTO subcategories (name, category_id, is_fund) VALUES (?, ?, 1)",
                            (base_w_fund, wants_cat_id),
                        )
                conn.commit()
    except Exception as exc:
        logger.warning("Error comprobando/migrando columnas en SQLite: %s", exc)

    # Migración defensiva idempotente de MonthlyBudget legacy a Compromisos Fijos (Spec 023)
    try:
        from backend.services.fixed_commitment_service import migrate_legacy_budgets_to_fixed_commitments

        db_mig = SessionLocal()
        try:
            migrate_legacy_budgets_to_fixed_commitments(db_mig)
        finally:
            db_mig.close()
    except Exception as exc:
        logger.warning("Error ejecutando migración de compromisos fijos: %s", exc)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
