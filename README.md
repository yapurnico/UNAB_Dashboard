# UEES Dashboard · CRM Analytics

Dashboard ejecutivo conectado a PostgreSQL (Hostinger) con FastAPI + HTML/CSS/JS.

## Stack
- **Backend**: FastAPI + psycopg2
- **Frontend**: HTML/CSS/JS vanilla + Chart.js
- **DB**: PostgreSQL en Hostinger
- **Deploy**: Railway

---

## Correr localmente

```bash
# 1. Instalar dependencias
pip install -r requirements.txt

# 2. Crear .env con las credenciales
cp .env.example .env

# 3. Correr el servidor
uvicorn main:app --reload --port 8000
```

Acceder en: http://localhost:8000

---

## Deploy en Railway

### Opción A — Desde GitHub (recomendado)

1. Subir este proyecto a un repo de GitHub:
```bash
git init
git add .
git commit -m "init dashboard"
git remote add origin https://github.com/TU_USUARIO/uees-dashboard.git
git push -u origin main
```

2. Ir a https://railway.app → **New Project** → **Deploy from GitHub repo**

3. Seleccionar el repo `uees-dashboard`

4. En **Variables de entorno** agregar:
```
DB_HOST     = nicoyapur
DB_NAME     = unab
DB_USER     = nicoyapur
DB_PASSWORD = Yapur2025###
DB_PORT     = 5432
```

5. Railway detecta automáticamente el `nixpacks.toml` y despliega.

6. En **Settings → Domains** → **Generate Domain** para obtener la URL pública.

### Opción B — Railway CLI

```bash
# Instalar CLI
npm install -g @railway/cli

# Login con la cuenta soporte@gruponods.com
railway login

# Inicializar proyecto
railway init

# Setear variables
railway variables set DB_HOST=nicoyapur DB_NAME=unab DB_USER=nicoyapur DB_PASSWORD="Yapur2025###" DB_PORT=5432

# Deploy
railway up
```

---

## Endpoints de la API

| Endpoint | Descripción |
|---|---|
| `GET /api/kpis` | KPIs globales |
| `GET /api/funnel` | Embudo de conversión |
| `GET /api/programas` | Detalle por programa |
| `GET /api/no-utiles` | Leads no útiles por motivo |
| `GET /api/top-conversion` | Top 8 programas por % conversión |
| `GET /api/avance-meta` | Avance vs meta por programa |

---

## Vistas PostgreSQL requeridas

- `agg_dim_contactos_leads` — columnas: programa, leads, en_gestion, no_util, op_venta, proc_pago, solicitados, admitidos, pagados, meta
- `agg_no_utiles` — columnas: subcategoria, leads_no_utiles
