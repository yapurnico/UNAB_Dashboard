from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import psycopg2
import psycopg2.extras
import os
from contextlib import contextmanager
from datetime import datetime
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

app = FastAPI(title="UEES Dashboard API")

# Initialise OpenAI Client
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

class ChatRequest(BaseModel):
    message: str
    context: str

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── DB config ────────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "database": os.getenv("DB_NAME",  "unab"),
    "user":     os.getenv("DB_USER",  "nicoyapur"),
    "password": os.getenv("DB_PASSWORD", "Yapur2025###"),
    "port":     int(os.getenv("DB_PORT", "5432")),
}

# ── Columnas reales de las vistas (confirmadas en pgAdmin) ────────────────────
# agg_dim_contactos_leads:
#   programa, leads, leads_en_gestion, leads_no_util, leads_op_venta,
#   leads_proc_pago, metas, solicitados, admitidos, pagados
#   (+ _aa variants: solicitados_aa, admitidos_aa, pagados_aa)
#
# agg_no_utiles:
#   leads_no_utiles, descripcion_sub

_cache: dict = {}
_last_update: datetime | None = None

@contextmanager
def get_db():
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        yield conn
    finally:
        conn.close()

def query(sql, params=None):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            return [dict(r) for r in cur.fetchall()]

def safe_int(v):
    try:
        return int(v) if v is not None and v != '' else 0
    except:
        return 0

def build_all_data():
    global _cache, _last_update

    # ── Leer vistas ──────────────────────────────────────────────────────────
    leads_rows = query("SELECT * FROM agg_dim_contactos_leads")
    noutiles_rows = query("""
        SELECT descripcion_sub, SUM(leads_no_utiles) AS leads_no_utiles
        FROM agg_no_utiles
        WHERE descripcion_sub IS NOT NULL
        GROUP BY descripcion_sub
        ORDER BY SUM(leads_no_utiles) DESC
        LIMIT 14
    """)

    # ── Mapear nombres correctos de columnas ─────────────────────────────────
    def g(row, key, default=0):
        return safe_int(row.get(key, default))

    total_leads  = sum(g(r, "leads")           for r in leads_rows)
    en_gestion   = sum(g(r, "leads_en_gestion") for r in leads_rows)
    no_util      = sum(g(r, "leads_no_util")    for r in leads_rows)
    op_venta     = sum(g(r, "leads_op_venta")   for r in leads_rows)
    proc_pago    = sum(g(r, "leads_proc_pago")  for r in leads_rows)
    solicitados    = sum(g(r, "solicitados")       for r in leads_rows)
    admitidos      = sum(g(r, "admitidos")         for r in leads_rows)
    pagados        = sum(g(r, "pagados")           for r in leads_rows)
    meta_total     = sum(g(r, "metas")             for r in leads_rows)
    solicitados_aa = sum(g(r, "solicitados_aa")    for r in leads_rows)
    admitidos_aa   = sum(g(r, "admitidos_aa")      for r in leads_rows)
    pagados_aa     = sum(g(r, "pagados_aa")        for r in leads_rows)

    kpis = {
        "total_leads":   total_leads,
        "en_gestion":    en_gestion,
        "gestion_pct":   round(en_gestion / total_leads * 100, 2) if total_leads else 0,
        "no_util":       no_util,
        "op_venta":      op_venta,
        "op_venta_pct":  round(op_venta / en_gestion * 100, 2) if en_gestion else 0,
        "proc_pago":     proc_pago,
        "proc_pago_pct": round(proc_pago / op_venta * 100, 2) if op_venta else 0,
        "solicitados":   solicitados,
        "admitidos":     admitidos,
        "pagados":       pagados,
        "meta_total":    meta_total,
        "solicitados_aa": solicitados_aa,
        "admitidos_aa":   admitidos_aa,
        "pagados_aa":     pagados_aa,
        "conversion":    round(pagados / total_leads * 100, 2) if total_leads else 0,
        "avance":        round(pagados / meta_total * 100, 2) if meta_total else 0,
    }

    funnel = [
        {"etapa": "Total Leads",     "valor": total_leads, "pct": 100},
        {"etapa": "En Gestión",      "valor": en_gestion,  "pct": round(en_gestion/total_leads*100,1) if total_leads else 0},
        {"etapa": "Op. de Venta",    "valor": op_venta,    "pct": round(op_venta/total_leads*100,1) if total_leads else 0},
        {"etapa": "Proceso de Pago", "valor": proc_pago,   "pct": round(proc_pago/total_leads*100,1) if total_leads else 0},
        {"etapa": "Pagados",         "valor": pagados,     "pct": round(pagados/total_leads*100,1) if total_leads else 0},
    ]

    # ── Programas ─────────────────────────────────────────────────────────────
    prog_map = {}
    for r in leads_rows:
        p = r.get("programa") or ""
        if not p:
            continue
        if p not in prog_map:
            prog_map[p] = {
                "programa":    p,
                "leads":       0,
                "en_gestion":  0,
                "no_util":     0,
                "op_venta":    0,
                "proc_pago":   0,
                "solicitados":    0,
                "admitidos":      0,
                "pagados":        0,
                "meta":           0,
                "solicitados_aa": 0,
                "admitidos_aa":   0,
                "pagados_aa":     0,
            }
        prog_map[p]["leads"]       += g(r, "leads")
        prog_map[p]["en_gestion"]  += g(r, "leads_en_gestion")
        prog_map[p]["no_util"]     += g(r, "leads_no_util")
        prog_map[p]["op_venta"]    += g(r, "leads_op_venta")
        prog_map[p]["proc_pago"]   += g(r, "leads_proc_pago")
        prog_map[p]["solicitados"]    += g(r, "solicitados")
        prog_map[p]["admitidos"]      += g(r, "admitidos")
        prog_map[p]["pagados"]        += g(r, "pagados")
        prog_map[p]["meta"]           += g(r, "metas")
        prog_map[p]["solicitados_aa"] += g(r, "solicitados_aa")
        prog_map[p]["admitidos_aa"]   += g(r, "admitidos_aa")
        prog_map[p]["pagados_aa"]     += g(r, "pagados_aa")

    programas = []
    for p in sorted(prog_map.values(), key=lambda x: x["leads"], reverse=True):
        p["conversion"] = round(p["pagados"] / p["leads"] * 100, 2) if p["leads"] else 0
        p["avance"]     = round(p["pagados"] / p["meta"] * 100, 2) if p["meta"] else 0
        programas.append(p)

    top_conv = sorted(
        [p for p in programas if p["leads"] > 10],
        key=lambda x: x["conversion"], reverse=True
    )[:8]

    avance_meta = sorted(
        [p for p in programas if p["meta"] > 0],
        key=lambda x: x["meta"], reverse=True
    )[:10]

    # ── No útiles ─────────────────────────────────────────────────────────────
    total_nu = sum(safe_int(r.get("leads_no_utiles")) for r in noutiles_rows)
    no_utiles_out = [
        {
            "subcategoria":    r["descripcion_sub"],        # nombre real de columna
            "leads_no_utiles": safe_int(r.get("leads_no_utiles")),
            "pct":             round(safe_int(r.get("leads_no_utiles")) / total_nu * 100, 2) if total_nu else 0,
        }
        for r in noutiles_rows
    ]

    _last_update = datetime.now()
    _cache = {
        "kpis":        kpis,
        "funnel":      funnel,
        "programas":   programas,
        "top_conv":    top_conv,
        "avance_meta": avance_meta,
        "no_utiles":   {"rows": no_utiles_out, "total": total_nu},
        "last_update": _last_update.strftime("%d/%m/%Y %H:%M:%S"),
    }
    return _cache

@app.on_event("startup")
def startup():
    try:
        build_all_data()
        print(f"[OK] Datos cargados: {_cache.get('last_update')}")
    except Exception as e:
        print(f"[ERROR] No se pudo conectar a la DB al iniciar: {e}")
        print(f"[INFO] Configuración DB_HOST={DB_CONFIG['host']} DB_NAME={DB_CONFIG['database']} DB_USER={DB_CONFIG['user']}")

@app.get("/api/all")
def get_all():
    if not _cache:
        try:
            build_all_data()
        except Exception as e:
            raise HTTPException(500, f"Error conectando a la base de datos: {str(e)}")
    return _cache

@app.post("/api/refresh")
def refresh():
    try:
        data = build_all_data()
        return {"ok": True, "last_update": data["last_update"]}
    except Exception as e:
        raise HTTPException(500, f"Error al refrescar: {str(e)}")

@app.get("/api/kpis")
def get_kpis():
    return get_all()["kpis"]

@app.get("/api/funnel")
def get_funnel():
    return get_all()["funnel"]

@app.get("/api/programas")
def get_programas():
    return get_all()["programas"]

@app.get("/api/no-utiles")
def get_no_utiles():
    return get_all()["no_utiles"]

@app.get("/api/top-conversion")
def get_top_conversion():
    return get_all()["top_conv"]

@app.get("/api/avance-meta")
def get_avance_meta():
    return get_all()["avance_meta"]

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def root():
    return FileResponse("static/index.html")

@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    try:
        page_context = req.context
        
        system_prompt = f"Eres un asistente de datos experto y consultor analítico de la universidad UEES. El usuario está viendo la vista: '{page_context}'. Responde de forma concisa, profesional y con insights accionables enfocados en admisiones, campañas y el embudo de ventas. Sé breve."
        
        data_summary = "No hay datos cargados."
        if _cache and "kpis" in _cache:
            kpis = _cache["kpis"]
            data_summary = (
                f"Métricas Rápidas: Total Leads: {kpis.get('total_leads', 0)}, "
                f"Conversión Global: {kpis.get('conversion', 0)}%, "
                f"Asignado vs Meta: {kpis.get('avance', 0)}% ({kpis.get('pagados',0)}/{kpis.get('meta_total',0)})."
            )
            if "top_conv" in _cache and _cache["top_conv"]:
                top = _cache["top_conv"][0]
                data_summary += f" Mejor programa: {top.get('programa', 'N/A')} ({top.get('conversion', 0)}%)."

        messages = [
            {"role": "system", "content": f"{system_prompt}\nDatos En Vivo:\n{data_summary}"},
            {"role": "user", "content": req.message}
        ]
        
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            max_tokens=300,
            temperature=0.6
        )
        return {"reply": response.choices[0].message.content}
    except Exception as e:
        raise HTTPException(500, f"Error en AI Chat: {str(e)}")
