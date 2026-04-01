# LinkedIn Autopublisher

Aplicación web para generar, programar y publicar posts en LinkedIn usando inteligencia artificial (Anthropic Claude) e integración con Microsoft Outlook (Microsoft Graph API).

## Características

- Generación de posts con IA usando Claude Sonnet
- Búsqueda de noticias recientes por categoría y palabra clave
- Programación de publicaciones en el calendario de Outlook
- Vista previa del post estilo LinkedIn
- Cola de posts programados
- Interfaz responsive con 5 pestañas

## Requisitos

- Python 3.11 o superior
- Cuenta de Anthropic con API Key activa
- Microsoft 365 con acceso a Microsoft Graph (para la integración de Outlook)

## Instalación local

```bash
git clone <URL_DEL_REPOSITORIO>
cd linkedin-autopublisher
pip install -r requirements.txt
```

Copia `.env.example` a `.env` y rellena tus credenciales:

```bash
cp .env.example .env
```

Inicia el servidor:

```bash
python -m uvicorn app:app --reload
```

La aplicación estará disponible en `http://localhost:8000`.

## Despliegue en Windows Server IIS

1. Instala el módulo **HttpPlatformHandler** en IIS.
2. Copia todos los archivos del proyecto a la carpeta del sitio (por ejemplo `C:\inetpub\wwwroot\linkedin-autopublisher`).
3. Crea el archivo `.env` con las credenciales reales en esa carpeta.
4. Crea la carpeta `logs\` dentro del directorio del sitio.
5. Asegúrate de que Python 3.11+ está en el `PATH` del sistema.
6. En el Administrador de IIS, apunta el sitio a la carpeta del proyecto. El archivo `web.config` ya configura el handler automáticamente.
7. Otorga permisos de escritura al usuario del pool de aplicaciones sobre la carpeta `logs\`.

## Cómo obtener las credenciales

### Anthropic API Key

1. Regístrate en [console.anthropic.com](https://console.anthropic.com).
2. Ve a **API Keys** y crea una nueva clave.
3. Cópiala en `ANTHROPIC_API_KEY` del archivo `.env`.

### Azure AD (Microsoft 365)

1. Accede al portal [portal.azure.com](https://portal.azure.com).
2. Ve a **Azure Active Directory → Registros de aplicaciones → Nuevo registro**.
3. Copia el **ID de aplicación (cliente)** → `MS_CLIENT_ID`.
4. Copia el **ID de directorio (inquilino)** → `MS_TENANT_ID`.
5. En **Certificados y secretos**, crea un nuevo secreto → `MS_CLIENT_SECRET`.
6. En **Permisos de API**, añade `Calendars.ReadWrite` (permiso de aplicación) y otorga consentimiento de administrador.
7. Rellena `MS_CALENDAR_USER` con el correo del usuario cuyo calendario se usará.

## Endpoints de la API

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/health` | Estado del servidor y variables de entorno |
| POST | `/api/generar-post` | Genera un post de LinkedIn con IA |
| POST | `/api/buscar-noticias` | Busca noticias recientes por categoría |
| POST | `/api/outlook/evento` | Crea un evento en el calendario de Outlook |
| GET | `/api/outlook/eventos` | Lista eventos "Publicar post" de los próximos 30 días |

### Ejemplo de uso

**Generar post:**
```bash
curl -X POST http://localhost:8000/api/generar-post \
  -H "Content-Type: application/json" \
  -d '{"contenido": "Lanzamos nueva función de IA", "tono": "Profesional", "hashtags": 4, "idioma": "es"}'
```

**Buscar noticias:**
```bash
curl -X POST http://localhost:8000/api/buscar-noticias \
  -H "Content-Type: application/json" \
  -d '{"categorias": ["IA y ML", "Tecnologia"], "keyword": "LLM"}'
```
