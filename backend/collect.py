import os, time, requests, re, html
from datetime import datetime, timezone
from backend.db import init_db, upsert_article, upsert_journal, get_conn

HEADERS = {"User-Agent": "JurnalScope/12.0 (open metadata research; contact: admin@example.com)"}
CROSSREF = "https://api.crossref.org/works"
OPENALEX = "https://api.openalex.org"

def clean_text(value):
    if not value: return ""
    if isinstance(value, list): value = " ".join(str(x) for x in value)
    value = re.sub(r"<[^>]+>", " ", str(value))
    return html.unescape(re.sub(r"\s+", " ", value)).strip()

def crossref_date(item):
    for key in ("published-online","published-print","published"):
        dp = item.get(key,{}).get("date-parts",[])
        if dp and dp[0]:
            parts = dp[0]
            return int(parts[0]), "-".join(str(x).zfill(2) for x in parts)
    return None, ""

def save_crossref_work(item):
    titles = item.get("title") or []
    year, date = crossref_date(item)
    container = item.get("container-title") or [""]
    issns = item.get("ISSN") or [""]
    authors = []
    for a in item.get("author",[])[:30]:
        name = " ".join(x for x in [a.get("given",""),a.get("family","")] if x).strip()
        if name: authors.append(name)
    doi = (item.get("DOI") or "").lower().strip()
    if not doi: return
    article = {
      "doi":doi, "provider_id":doi, "title":clean_text(titles[0] if titles else ""),
      "authors":"; ".join(authors), "abstract":clean_text(item.get("abstract","")),
      "journal_title":clean_text(container[0] if container else ""),
      "issn":issns[0] if issns else "", "publication_year":year, "published_date":date,
      "url":item.get("URL",""), "pdf_url":"", "source_provider":"Crossref",
      "country_hint":"Indonesia"
    }
    upsert_article(article)
    if article["journal_title"]:
        upsert_journal({
          "provider_id":article["issn"] or article["journal_title"].lower(),
          "journal_title":article["journal_title"], "issn":article["issn"],
          "publisher":clean_text(item.get("publisher","")), "country_code":"",
          "homepage_url":"", "works_count":None, "source_provider":"Crossref"
        })

def run_logged(provider, fn):
    with get_conn() as conn:
        row = conn.execute("INSERT INTO ingestion_runs(provider,status) VALUES (%s,'running') RETURNING id",(provider,)).fetchone()
        run_id = row["id"]
        conn.commit()
    try:
        a,j,msg = fn()
        status = "success"
    except Exception as e:
        a,j,msg,status = 0,0,str(e)[:1000],"error"
        raise
    finally:
        with get_conn() as conn:
            conn.execute("""UPDATE ingestion_runs SET finished_at=NOW(),articles_added=%s,journals_added=%s,status=%s,message=%s WHERE id=%s""",
                         (locals().get("a",0),locals().get("j",0),locals().get("status","error"),locals().get("msg",""),run_id))
            conn.commit()

def collect_crossref(target=15000, batch=1000):
    def job():
        added_est = 0
        cursor = "*"
        # Query affiliation is a broad discovery strategy, not a guarantee of Indonesian publication origin.
        while added_est < target:
            params = {"query.affiliation":"Indonesia","rows":min(batch,target-added_est),
                      "cursor":cursor,"select":"DOI,title,author,abstract,container-title,ISSN,published,published-online,published-print,URL,publisher",
                      "mailto":"jurnalscope@example.com"}
            r = requests.get(CROSSREF,params=params,headers=HEADERS,timeout=45)
            r.raise_for_status()
            data = r.json().get("message",{})
            items = data.get("items",[])
            if not items: break
            for item in items:
                save_crossref_work(item)
            added_est += len(items)
            cursor = data.get("next-cursor")
            if not cursor: break
            time.sleep(1.1)
        return added_est,0,f"Crossref diproses: {added_est} record (jumlah baru bisa lebih sedikit karena deduplikasi)."
    run_logged("Crossref",job)

def collect_openalex_sources(target=8000, per_page=200):
    def job():
        count=0; page=1
        key=os.getenv("OPENALEX_API_KEY","")
        while count < target:
            params={"filter":"country_code:ID,type:journal","per-page":min(per_page,target-count),"page":page}
            if key: params["api_key"]=key
            r=requests.get(f"{OPENALEX}/sources",params=params,headers=HEADERS,timeout=45)
            if r.status_code == 401 or r.status_code == 403:
                raise RuntimeError("OpenAlex menolak permintaan. Periksa OPENALEX_API_KEY dan kuota API.")
            r.raise_for_status()
            results=r.json().get("results",[])
            if not results: break
            for s in results:
                issns=s.get("issn") or []
                issn=issns[0] if issns else ""
                upsert_journal({
                  "provider_id":s.get("id",""), "journal_title":s.get("display_name",""),
                  "issn":issn, "publisher":s.get("host_organization_name",""),
                  "country_code":s.get("country_code","ID") or "ID",
                  "homepage_url":s.get("homepage_url") or "", "works_count":s.get("works_count"),
                  "source_provider":"OpenAlex"
                })
                count += 1
            page += 1
            time.sleep(0.25)
        return 0,count,f"OpenAlex sources diproses: {count}. Katalog Indonesia mungkin tidak mencapai target 8.000."
    run_logged("OpenAlex Sources",job)

def main():
    init_db()
    article_target=int(os.getenv("ARTICLE_TARGET","15000"))
    journal_target=int(os.getenv("JOURNAL_TARGET","8000"))
    collect_crossref(article_target)
    collect_openalex_sources(journal_target)

if __name__=="__main__":
    main()
