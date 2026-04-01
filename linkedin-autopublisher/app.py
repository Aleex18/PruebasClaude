import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="LinkedIn Autopublisher", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Token cache para Microsoft Graph ──────────────────────────────────────────
_ms_token_cache: dict = {"token": None, "expires_at": 0.0}


async def get_ms_token() -> str:
    """Obtiene (o renueva desde caché) el token de Microsoft Graph."""
    if _ms_token_cache["token"] and time.time() < _ms_token_cache["expires_at"] - 60:
        return _ms_token_cache["token"]

    tenant_id = os.getenv("MS_TENANT_ID")
    client_id = os.getenv("MS_CLIENT_ID")
    client_secret = os.getenv("MS_CLIENT_SECRET")

    if not all([tenant_id, client_id, client_secret]):
        raise HTTPException(
            status_code=503,
            detail="Credenciales de Microsoft no configuradas. Revisa el archivo .env.",
        )

    url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    data = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": "https://graph.microsoft.com/.default",
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(url, data=data)

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Error al obtener token de Microsoft: {response.text}",
        )

    token_data = response.json()
    _ms_token_cache["token"] = token_data["access_token"]
    _ms_token_cache["expires_at"] = time.time() + token_data.get("expires_in", 3600)
    return _ms_token_cache["token"]


# ─── Modelos Pydantic ──────────────────────────────────────────────────────────
class GenerarPostRequest(BaseModel):
    contenido: str
    tono: str
    hashtags: int = 4
    idioma: str = "es"


class BuscarNoticiasRequest(BaseModel):
    categorias: list[str]
    keyword: str = ""


class OutlookEventoRequest(BaseModel):
    texto: str
    fecha: str
    hora: str
    titulo: str


# ─── Endpoints ─────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    anthropic_ok = bool(os.getenv("ANTHROPIC_API_KEY"))
    ms_ok = all([
        os.getenv("MS_CLIENT_ID"),
        os.getenv("MS_CLIENT_SECRET"),
        os.getenv("MS_TENANT_ID"),
    ])
    return {
        "status": "ok",
        "anthropic_configurado": anthropic_ok,
        "microsoft_configurado": ms_ok,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/generar-post")
async def generar_post(req: GenerarPostRequest):
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="ANTHROPIC_API_KEY no configurada. Revisa el archivo .env.",
        )

    tonos = {
        "Profesional": "profesional y formal",
        "Reflexivo": "reflexivo e introspectivo",
        "Inspirador": "inspirador y motivador",
        "Educativo": "educativo y didáctico",
        "Conversacional": "conversacional y cercano",
        "Analitico": "analítico y basado en datos",
    }
    tono_desc = tonos.get(req.tono, req.tono)

    prompt = (
        f"Crea un post para LinkedIn en español con un tono {tono_desc}. "
        f"El post debe tener como máximo 1200 caracteres. "
        f"Incluye exactamente {req.hashtags} hashtags relevantes al final. "
        f"No uses markdown (sin asteriscos, sin almohadillas para títulos). "
        f"El post debe estar basado en el siguiente contenido:\n\n{req.contenido}"
    )

    payload = {
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": prompt}],
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=payload,
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Error al llamar a Anthropic: {response.text}",
        )

    result = response.json()
    post_text = result["content"][0]["text"]
    return {"post": post_text}


@app.post("/api/buscar-noticias")
async def buscar_noticias(req: BuscarNoticiasRequest):
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="ANTHROPIC_API_KEY no configurada. Revisa el archivo .env.",
        )

    categorias_str = ", ".join(req.categorias) if req.categorias else "general"
    keyword_str = f' relacionadas con "{req.keyword}"' if req.keyword else ""

    prompt = (
        f"Busca las 5 noticias más recientes sobre las categorías: {categorias_str}{keyword_str}. "
        f"Para cada noticia devuelve un objeto JSON con los campos: "
        f'title (título), summary (resumen en 2 frases), source (fuente), category (categoría). '
        f"Responde ÚNICAMENTE con un array JSON válido, sin texto adicional."
    )

    payload = {
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 2048,
        "tools": [
            {
                "type": "web_search_20250305",
                "name": "web_search",
            }
        ],
        "messages": [{"role": "user", "content": prompt}],
    }

    async with httpx.AsyncClient(timeout=90.0) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "anthropic-beta": "web-search-2025-03-05",
                "content-type": "application/json",
            },
            json=payload,
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Error al llamar a Anthropic: {response.text}",
        )

    result = response.json()

    # Extraer el texto de la respuesta (puede haber bloques de tool_use antes)
    noticias_json = "[]"
    for block in result.get("content", []):
        if block.get("type") == "text":
            noticias_json = block["text"]
            break

    import json
    try:
        # Limpiar posibles bloques de código Markdown
        cleaned = noticias_json.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("```")[1]
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
            cleaned = cleaned.strip()
        noticias = json.loads(cleaned)
    except json.JSONDecodeError:
        noticias = []

    return {"noticias": noticias}


@app.post("/api/outlook/evento")
async def crear_evento(req: OutlookEventoRequest):
    token = await get_ms_token()
    user = os.getenv("MS_CALENDAR_USER")
    timezone_ms = os.getenv("MS_TIMEZONE", "Romance Standard Time")

    if not user:
        raise HTTPException(
            status_code=503,
            detail="MS_CALENDAR_USER no configurado. Revisa el archivo .env.",
        )

    start_dt = f"{req.fecha}T{req.hora}:00"
    # El evento dura 30 minutos
    start_obj = datetime.fromisoformat(start_dt)
    end_obj = start_obj + timedelta(minutes=30)
    end_dt = end_obj.strftime("%Y-%m-%dT%H:%M:%S")

    evento = {
        "subject": req.titulo,
        "body": {
            "contentType": "text",
            "content": req.texto,
        },
        "start": {"dateTime": start_dt, "timeZone": timezone_ms},
        "end": {"dateTime": end_dt, "timeZone": timezone_ms},
    }

    url = f"https://graph.microsoft.com/v1.0/users/{user}/calendar/events"

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=evento,
        )

    if response.status_code not in (200, 201):
        raise HTTPException(
            status_code=502,
            detail=f"Error al crear evento en Outlook: {response.text}",
        )

    evento_creado = response.json()
    return {"ok": True, "evento_id": evento_creado.get("id", "")}


@app.get("/api/outlook/eventos")
async def obtener_eventos():
    token = await get_ms_token()
    user = os.getenv("MS_CALENDAR_USER")
    timezone_ms = os.getenv("MS_TIMEZONE", "Romance Standard Time")

    if not user:
        raise HTTPException(
            status_code=503,
            detail="MS_CALENDAR_USER no configurado. Revisa el archivo .env.",
        )

    now = datetime.now(timezone.utc)
    end = now + timedelta(days=30)
    start_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    end_str = end.strftime("%Y-%m-%dT%H:%M:%SZ")

    url = (
        f"https://graph.microsoft.com/v1.0/users/{user}/calendarView"
        f"?startDateTime={start_str}&endDateTime={end_str}"
        f"&$filter=startswith(subject,'Publicar post')"
        f"&$select=id,subject,start,body"
        f"&$top=50"
    )

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Prefer": f'outlook.timezone="{timezone_ms}"',
            },
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Error al obtener eventos de Outlook: {response.text}",
        )

    data = response.json()
    eventos = []
    for item in data.get("value", []):
        eventos.append({
            "id": item.get("id", ""),
            "date": item.get("start", {}).get("dateTime", ""),
            "text": item.get("body", {}).get("content", ""),
            "status": "pendiente",
        })

    return {"eventos": eventos}


# ─── Servir frontend ───────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def root():
    return FileResponse("static/index.html")
