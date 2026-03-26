import sqlite3
import os
from pathlib import Path

DB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
DB_PATH = os.path.join(DB_DIR, 'projects.db')


def get_db_path():
    os.makedirs(DB_DIR, exist_ok=True)
    return DB_PATH


def get_db():
    db = sqlite3.connect(get_db_path())
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS quotations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quotation_number TEXT UNIQUE,
            client_name TEXT NOT NULL,
            project_name TEXT DEFAULT '',
            project_description TEXT DEFAULT '',
            systems TEXT DEFAULT '',
            amount REAL DEFAULT 0,
            currency TEXT DEFAULT 'SAR',
            date_created TEXT DEFAULT '',
            date_submitted TEXT DEFAULT '',
            status TEXT DEFAULT 'Draft',
            location TEXT DEFAULT '',
            contact_person TEXT DEFAULT '',
            contact_phone TEXT DEFAULT '',
            contact_email TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS quotations_fts USING fts5(
            quotation_number,
            client_name,
            project_name,
            project_description,
            systems,
            status,
            location,
            contact_person,
            notes,
            content='quotations',
            content_rowid='id'
        );

        -- Triggers to keep FTS in sync
        CREATE TRIGGER IF NOT EXISTS quotations_ai AFTER INSERT ON quotations BEGIN
            INSERT INTO quotations_fts(rowid, quotation_number, client_name, project_name,
                project_description, systems, status, location, contact_person, notes)
            VALUES (new.id, new.quotation_number, new.client_name, new.project_name,
                new.project_description, new.systems, new.status, new.location,
                new.contact_person, new.notes);
        END;

        CREATE TRIGGER IF NOT EXISTS quotations_ad AFTER DELETE ON quotations BEGIN
            INSERT INTO quotations_fts(quotations_fts, rowid, quotation_number, client_name,
                project_name, project_description, systems, status, location, contact_person, notes)
            VALUES ('delete', old.id, old.quotation_number, old.client_name, old.project_name,
                old.project_description, old.systems, old.status, old.location,
                old.contact_person, old.notes);
        END;

        CREATE TRIGGER IF NOT EXISTS quotations_au AFTER UPDATE ON quotations BEGIN
            INSERT INTO quotations_fts(quotations_fts, rowid, quotation_number, client_name,
                project_name, project_description, systems, status, location, contact_person, notes)
            VALUES ('delete', old.id, old.quotation_number, old.client_name, old.project_name,
                old.project_description, old.systems, old.status, old.location,
                old.contact_person, old.notes);
            INSERT INTO quotations_fts(rowid, quotation_number, client_name, project_name,
                project_description, systems, status, location, contact_person, notes)
            VALUES (new.id, new.quotation_number, new.client_name, new.project_name,
                new.project_description, new.systems, new.status, new.location,
                new.contact_person, new.notes);
        END;
    """)
    db.commit()
    db.close()


def rebuild_fts():
    db = get_db()
    db.execute("INSERT INTO quotations_fts(quotations_fts) VALUES('rebuild')")
    db.commit()
    db.close()
