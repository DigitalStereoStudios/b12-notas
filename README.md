# Robot de notas de B12 Radio

Cada media hora este robot:

1. Lee las publicaciones nuevas del Instagram **@velezporlamanana** (API oficial de Instagram, cuenta propia).
2. Le pide a Gemini la nota —titular, lead y cuerpo— usando **solo** lo que dice la publicación, el texto de la imagen y los capítulos del programa.
3. Busca en los capítulos del vivo de YouTube el minuto en que se trató el tema y lo embebe ahí.
4. Enlaza la nota con otras del mismo tema y arma las páginas en `docs/`.

Instagram manda: si se borra una publicación, la nota se retira; si se corrige el texto, la nota se vuelve a escribir;
si el texto lleva `#nob12`, no se publica.

## Llaves (Settings → Secrets and variables → Actions)

| Nombre | Qué es |
|---|---|
| `GEMINI_API_KEY` | Llave gratuita de Google AI Studio |
| `IG_TOKEN` | Token de Instagram de la cuenta del programa |
| `IG_USER_ID` | Solo si el token es de una página de Facebook |
| `GH_PAT` | Opcional: permite guardar solo el token de Instagram cuando se renueva |

## Ajustes

Todo está en `config.json`: cuántas notas por corrida, la dirección del sitio (`url_base`),
`modo_prueba` (mientras esté en `true` el sitio le pide a Google que no lo indexe) y el código de AdSense.

## Probar sin llaves

    python3 robot/robot.py --muestra prueba/publicaciones.json --respuestas prueba/respuestas.json --videos prueba/videos.json
