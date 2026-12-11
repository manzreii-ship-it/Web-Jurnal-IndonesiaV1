import os
import psycopg
from psycopg.rows import dict_row

def get_conn():
    url = os.getenv("DATABASE_URL")
    if not url:
        try:
            import streamlit as st
            url = st.secrets.get("DATABASE_URL")
        except Exception:
            url = None
    if not url:
        raise RuntimeError("DATABASE_URL belum diatur. Tambahkan Neon PostgreSQL connection string.")
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=15)

def init_db():
    sql = """
    CREATE TABLE IF NOT EXISTS articles (
      id BIGSERIAL PRIMARY KEY,
      doi TEXT UNIQUE,
      provider_id TEXT,
      title TEXT,
      authors TEXT,
      abstract TEXT,
      journal_title TEXT,
      issn TEXT,
      publication_year INTEGER,
      published_date TEXT,
      url TEXT,
      pdf_url TEXT,
      source_provider TEXT NOT NULL,
      country_hint TEXT,
      created_at TIMESTAMPTZ DEFAULT NOW(),
      updated_at TIMESTAMPTZ DEFAULT NOW()
    );
    CREATE INDEX IF NOT EXISTS idx_articles_title ON articles USING GIN (to_tsvector('simple', coalesce(title,'')));
    CREATE INDEX IF NOT EXISTS idx_articles_journal ON articles (journal_title);
    CREATE INDEX IF NOT EXISTS idx_articles_year ON articles (publication_year);
    CREATE TABLE IF NOT EXISTS journals (
      id BIGSERIAL PRIMARY KEY,
      provider_id TEXT,
      journal_title TEXT NOT NULL,
      issn TEXT,
      publisher TEXT,
      country_code TEXT,
      homepage_url TEXT,
      works_count BIGINT,
      source_provider TEXT NOT NULL,
      created_at TIMESTAMPTZ DEFAULT NOW(),
      updated_at TIMESTAMPTZ DEFAULT NOW(),
      UNIQUE (source_provider, provider_id),
      UNIQUE (issn)
    );
    CREATE INDEX IF NOT EXISTS idx_journals_title ON journals (journal_title);
    CREATE TABLE IF NOT EXISTS ingestion_state (
      provider TEXT PRIMARY KEY,
      cursor_value TEXT,
      page_number INTEGER DEFAULT 1,
      last_run TIMESTAMPTZ,
      status TEXT,
      message TEXT
    );
    CREATE TABLE IF NOT EXISTS ingestion_runs (
      id BIGSERIAL PRIMARY KEY,
      provider TEXT,
      started_at TIMESTAMPTZ DEFAULT NOW(),
      finished_at TIMESTAMPTZ,
      articles_added INTEGER DEFAULT 0,
      journals_added INTEGER DEFAULT 0,
      status TEXT,
      message TEXT
    );
    """
    with get_conn() as conn:
        conn.execute(sql)
        conn.commit()

def upsert_article(a):
    sql = """
    INSERT INTO articles
    (doi, provider_id, title, authors, abstract, journal_title, issn,
     publication_year, published_date, url, pdf_url, source_provider, country_hint, updated_at)
    VALUES (%(doi)s,%(provider_id)s,%(title)s,%(authors)s,%(abstract)s,%(journal_title)s,%(issn)s,
     %(publication_year)s,%(published_date)s,%(url)s,%(pdf_url)s,%(source_provider)s,%(country_hint)s,NOW())
    ON CONFLICT (doi) DO UPDATE SET
      title=COALESCE(NULLIF(EXCLUDED.title,''), articles.title),
      authors=COALESCE(NULLIF(EXCLUDED.authors,''), articles.authors),
      abstract=COALESCE(NULLIF(EXCLUDED.abstract,''), articles.abstract),
      journal_title=COALESCE(NULLIF(EXCLUDED.journal_title,''), articles.journal_title),
      issn=COALESCE(NULLIF(EXCLUDED.issn,''), articles.issn),
      publication_year=COALESCE(EXCLUDED.publication_year, articles.publication_year),
      published_date=COALESCE(NULLIF(EXCLUDED.published_date,''), articles.published_date),
      url=COALESCE(NULLIF(EXCLUDED.url,''), articles.url),
      pdf_url=COALESCE(NULLIF(EXCLUDED.pdf_url,''), articles.pdf_url),
      updated_at=NOW()
    """
    with get_conn() as conn:
        conn.execute(sql, a)
        conn.commit()

def upsert_journal(j):
    # Prefer ISSN as global deduplication key; fallback provider + provider_id.
    with get_conn() as conn:
        if j.get("issn"):
            conn.execute("""
              INSERT INTO journals (provider_id,journal_title,issn,publisher,country_code,homepage_url,works_count,source_provider,updated_at)
              VALUES (%(provider_id)s,%(journal_title)s,%(issn)s,%(publisher)s,%(country_code)s,%(homepage_url)s,%(works_count)s,%(source_provider)s,NOW())
              ON CONFLICT (issn) DO UPDATE SET
                journal_title=COALESCE(NULLIF(EXCLUDED.journal_title,''),journals.journal_title),
                publisher=COALESCE(NULLIF(EXCLUDED.publisher,''),journals.publisher),
                country_code=COALESCE(NULLIF(EXCLUDED.country_code,''),journals.country_code),
                homepage_url=COALESCE(NULLIF(EXCLUDED.homepage_url,''),journals.homepage_url),
                works_count=GREATEST(COALESCE(EXCLUDED.works_count,0),COALESCE(journals.works_count,0)),
                updated_at=NOW()
            """, j)
        else:
            conn.execute("""
              INSERT INTO journals (provider_id,journal_title,issn,publisher,country_code,homepage_url,works_count,source_provider,updated_at)
              VALUES (%(provider_id)s,%(journal_title)s,%(issn)s,%(publisher)s,%(country_code)s,%(homepage_url)s,%(works_count)s,%(source_provider)s,NOW())
              ON CONFLICT (source_provider,provider_id) DO UPDATE SET
                journal_title=EXCLUDED.journal_title, updated_at=NOW()
            """, j)
        conn.commit()

def get_counts():
    with get_conn() as conn:
        a = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
        j = conn.execute("SELECT COUNT(*) AS n FROM journals").fetchone()["n"]
        return a, j

def search_articles(query="", year=None, journal=""):
    sql = """SELECT doi,title,authors,abstract,journal_title,issn,publication_year,published_date,url,pdf_url,source_provider
             FROM articles WHERE (%s='' OR (title ILIKE %s OR authors ILIKE %s OR abstract ILIKE %s OR doi ILIKE %s))
             AND (%s IS NULL OR publication_year=%s)
             AND (%s='' OR journal_title ILIKE %s)
             ORDER BY publication_year DESC NULLS LAST, title LIMIT 5000"""
    pattern = f"%{query}%"
    jpattern = f"%{journal}%"
    with get_conn() as conn:
        rows = conn.execute(sql, (query,pattern,pattern,pattern,pattern,year,year,journal,jpattern)).fetchall()
        return [dict(r) for r in rows]

def search_journals(query=""):
    with get_conn() as conn:
        rows = conn.execute("""SELECT journal_title,issn,publisher,country_code,homepage_url,works_count,source_provider
          FROM journals WHERE (%s='' OR journal_title ILIKE %s OR issn ILIKE %s)
          ORDER BY works_count DESC NULLS LAST, journal_title LIMIT 5000""",
          (query,f"%{query}%",f"%{query}%")).fetchall()
        return [dict(r) for r in rows]

def recent_runs():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT provider,started_at,finished_at,articles_added,journals_added,status,message FROM ingestion_runs ORDER BY id DESC LIMIT 20"
        ).fetchall()]
