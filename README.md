# paz-bot · automatización de PAZ para @oxitocinafx2.0

Reemplaza a LinktoDM en la cuarta cuenta. Corre solo cada 10 minutos en GitHub Actions, gratis, con la conexión de Instagram de Composio.

## Qué responde
| Llega | Responde |
|---|---|
| Comentario con PAZ / APP / LA APP (o meditación, dormir) | Mensaje privado con el botón «Descargar gratis» + respuesta pública (5 variantes) |
| DM o respuesta a historia con esas palabras | Audio 1 de Barbie + link + «¿Cómo la descargo? 📱» |
| +2 h | Audio 2 + link + «¿Pudiste descargarla?» con «Ya la descargué ✅» / «No me abre 😕» |
| +22 h, si no respondió nada | Recordatorio con link |
| «Ya la descargué» | Cierre con la «Recarga de gratitud», se cortan los recordatorios |
| «No me abre» / «¿Cómo la descargo?» | Ayuda (abrir en el navegador) + link |
| Respuesta a historia sin palabra | Ofrece la app, 1 vez cada 7 días por persona |
| Otro DM sin palabra | Red de seguridad con link + «Hablar contigo 💬», 1 vez cada 7 días |
| «Hablar contigo» | El bot se calla 7 días con esa persona: le respondés vos |

Todo respeta las reglas de Meta: una sola respuesta privada por comentario (hasta 7 días después) y mensajes dentro de las 24 h desde el último mensaje de la persona.

## Instalación (una sola vez)
1. En Composio (dashboard → Settings → API Keys) creá una clave de API del proyecto donde está conectada oxitocinafx2.0.
2. En este repo: Settings → Secrets and variables → Actions → New repository secret. Nombre `COMPOSIO_API_KEY`, valor: la clave. Nunca la pegues en un chat ni en un archivo.
3. Actions → paz-bot → Run workflow (primera vuelta). La primera vuelta solo marca como vistos los comentarios y mensajes viejos: no le escribe a nadie.

## Privacidad
El repo es público para que GitHub Actions sea gratis. El código no tiene claves y el estado (`state.enc`) va cifrado con una clave que sale del secreto.

## Ojo
- GitHub a veces atrasa los cron: la respuesta puede tardar de 10 a 30 min.
- Si cambiás los textos, se editan arriba de todo en `bot.py`.
- Para pausarlo: Actions → paz-bot → «Disable workflow».
