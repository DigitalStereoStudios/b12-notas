#!/usr/bin/env python3
"""Robot de notas de B12 Radio.
Lee las publicaciones del Instagram propio, pide a Gemini la nota (solo con lo que dice la
publicación y el programa), busca el momento en el programa por los capítulos del video,
enlaza notas relacionadas y genera las páginas en docs/.
Solo usa la biblioteca estándar de Python. Llaves por variables de entorno:
GEMINI_API_KEY, IG_TOKEN, IG_USER_ID (solo si el token es de Facebook), GH_PAT (opcional)."""
import os, sys, json, re, time, base64, hashlib, subprocess, unicodedata, argparse
import urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sitio

def ruta(*p): return os.path.join(RAIZ, *p)
def lee(p, d):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return d
def guarda(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False, indent=1)
def aviso(*a): print('[robot]', *a, flush=True)

def http(url, datos=None, cabeceras=None, binario=False, intentos=3, sin_espera=()):
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, data=datos, headers=cabeceras or {'User-Agent': 'b12-robot/1.0'})
            with urllib.request.urlopen(req, timeout=90) as r:
                b = r.read()
                return b if binario else b.decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            cuerpo = e.read().decode('utf-8', 'replace')[:400]
            if e.code in (429, 500, 502, 503) and e.code not in sin_espera and i < intentos - 1:
                time.sleep(20 * (i + 1)); continue
            raise RuntimeError(f'HTTP {e.code} en {url.split("?")[0]}: {cuerpo}')
        except Exception as e:
            if i < intentos - 1: time.sleep(5); continue
            raise RuntimeError(f'Sin respuesta de {url.split("?")[0]}: {e}')

# ───────── Instagram (API oficial, cuenta propia) ─────────
CAMPOS = 'id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,timestamp,children{media_type,media_url,thumbnail_url}'
def instagram(cfg):
    tok = os.environ.get('IG_TOKEN', '').strip()
    if not tok: raise RuntimeError('Falta la llave IG_TOKEN')
    n = cfg['publicaciones_a_revisar']
    if tok.startswith('IG'):   # token de "Instagram API con inicio de sesión de Instagram"
        url = f'https://graph.instagram.com/me/media?fields={CAMPOS}&limit={n}&access_token={tok}'
    else:                      # token de página de Facebook (no vence)
        uid = os.environ.get('IG_USER_ID', '').strip() or str(cfg.get('instagram_user_id', '')).strip()
        if not uid: raise RuntimeError('Con token de Facebook hace falta el número de la cuenta de Instagram (instagram_user_id en config.json)')
        url = f'https://graph.facebook.com/{cfg.get("graph_version", "v27.0")}/{uid}/media?fields={CAMPOS}&limit={n}&access_token={tok}'
    return json.loads(http(url)).get('data', [])

def renueva_token(estado):
    """Los tokens IG duran 60 días; se renuevan cada semana. Si cambia, se guarda en los secretos."""
    tok = os.environ.get('IG_TOKEN', '').strip()
    if not tok.startswith('IG'): return
    hoy = datetime.now(timezone.utc)
    ult = estado.get('token_renovado')
    if ult and (hoy - datetime.fromisoformat(ult)).days < 7: return
    try:
        r = json.loads(http('https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=' + tok))
        estado['token_renovado'] = hoy.isoformat()
        estado['token_vence'] = (hoy + timedelta(seconds=int(r.get('expires_in', 0)))).isoformat()
        nuevo = r.get('access_token', tok)
        if nuevo != tok:
            if os.environ.get('GH_PAT'):
                subprocess.run(['gh', 'secret', 'set', 'IG_TOKEN', '--body', nuevo], check=True,
                               env=dict(os.environ, GH_TOKEN=os.environ['GH_PAT']))
                aviso('token de Instagram renovado y guardado')
            else:
                estado['alerta'] = 'El token de Instagram cambió al renovarse y no hay GH_PAT para guardarlo: hay que pegar uno nuevo antes de ' + estado['token_vence'][:10]
        else: aviso('token de Instagram renovado; vence', estado['token_vence'][:10])
    except Exception as e:
        aviso('no se pudo renovar el token:', e)

# ───────── Programa en YouTube (feeds públicos, sin llave) ─────────
NS = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015', 'm': 'http://search.yahoo.com/mrss/'}
def capitulos(desc):
    caps = []
    for l in (desc or '').splitlines():
        m = re.match(r'^\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s+[-–—|]?\s*(.{3,120})$', l)
        if m: caps.append({'seg': int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)), 't': m.group(4).strip()})
    return caps if len(caps) >= 3 else []
def resumen_emision(desc):
    """El texto de la descripción del video (lo que el equipo escribe sobre la emisión), sin capítulos, enlaces ni hashtags."""
    lineas = [l.strip() for l in (desc or '').splitlines()]
    utiles = [l for l in lineas if len(l) > 60 and not re.match(r'^\s*(\d{1,2}:)?\d{1,2}:\d{2}\s', l) and 'http' not in l and not l.startswith('#')]
    return ' '.join(utiles)[:2800]
def videos_programa(cfg):
    vistos, out = set(), []
    feeds = ['https://www.youtube.com/feeds/videos.xml?playlist_id=' + p for p in cfg['playlists_programa']]
    feeds.append('https://www.youtube.com/feeds/videos.xml?channel_id=' + cfg['canal_youtube'])
    for u in feeds:
        try: raiz = ET.fromstring(http(u))
        except Exception as e: aviso('feed de YouTube sin leer:', e); continue
        for e in raiz.findall('a:entry', NS):
            vid = e.findtext('yt:videoId', '', NS)
            if not vid or vid in vistos: continue
            vistos.add(vid)
            desc = e.findtext('m:group/m:description', '', NS)
            out.append({'id': vid, 't': e.findtext('a:title', '', NS), 'f': e.findtext('a:published', '', NS), 'caps': capitulos(desc), 'd': resumen_emision(desc)})
    return out

# ───────── Gemini ─────────
PROMPT = """Eres el redactor de B12 Radio, el portal de noticias del programa colombiano «Vélez por la Mañana».
Convierte UNA publicación del Instagram del programa en una nota informativa para la web.

REGLAS QUE NO SE ROMPEN
1. Usa SOLO hechos que estén en el texto de la publicación o en el texto visible de la imagen. Los resúmenes y capítulos de las emisiones sirven únicamente para ubicar el minuto del video, no para sacar datos. No agregues cifras, nombres, cargos, fechas, citas ni contexto que no estén ahí. Si no lo sabes, no lo escribas.
2. No atribuyas frases ni análisis a quien no los dijo. Si la publicación nombra a quien habla (por ejemplo una sección o un analista), respétalo; si no lo nombra, atribuye a «Vélez por la Mañana» o «el programa».
3. Las citas textuales solo si aparecen entre comillas en la fuente, palabra por palabra.
4. Si es opinión, comentario o análisis, dilo en el texto y marca el tipo; no lo presentes como hecho.
5. Si la fuente da poco material, escribe una nota breve (2 párrafos). No rellenes.
6. Español de Colombia, tono sobrio de periódico, sin adjetivos de relleno, sin emojis, sin hashtags, sin signos de admiración. Los hashtags de la publicación son solo pistas (sección, analista, tema): úsalos para atribuir bien, no los copies.
7. Si la publicación es publicidad, un saludo, un meme, una promoción del programa o no contiene una noticia, responde publicar=false y explica el motivo.
8. Si trata de acusaciones penales, muertes, menores de edad o salud de una persona, marca sensible=true y usa lenguaje prudente («según», «presunto»).

QUÉ ENTREGAR (JSON, sin texto adicional)
{"publicar": true/false, "motivo": "", "tipo": "noticia|analisis|opinion", "seccion": "colombia|mundo|economia|deportes|tecnologia|entretenimiento",
 "titular": "máx. 95 caracteres, informativo, sin punto final",
 "lead": "una o dos frases, máx. 260 caracteres, con lo esencial",
 "cuerpo": ["párrafo 1", "párrafo 2", "..."],
 "etiquetas": ["2 a 5 temas en minúscula, p. ej. reforma tributaria"],
 "video_id": "id del video del programa donde se trató, o cadena vacía",
 "video_seg": segundo exacto de inicio tomado de los capítulos que te doy, o 0,
 "video_evidencia": "frase copiada tal cual del resumen o del título del capítulo de esa emisión donde se menciona el mismo hecho, o cadena vacía",
 "relacionadas": ["slug de notas ya publicadas sobre el mismo tema, máx. 3"],
 "sensible": true/false}
Para video_id y video_seg elige únicamente entre los videos y capítulos listados, y solo si el capítulo trata el mismo hecho o la misma persona o entidad principal de la publicación. Un tema parecido no basta: ante la duda, deja video_id vacío y video_seg en 0.
Si los hashtags o el texto nombran una sección o un analista del programa (por ejemplo #DeBuenaFuente, #DatoMataRelato o un nombre propio), elige el capítulo de esa sección o de ese analista antes que uno general sobre el mismo tema.
"""
MODELO_OK = []
def a_json(txt):
    """Lee el JSON que devuelve el modelo; si viene con adornos o comas sobrantes, intenta repararlo."""
    txt = re.sub(r'^```(?:json)?|```$', '', (txt or '').strip(), flags=re.M).strip()
    try: return json.loads(txt)
    except Exception: pass
    i, j = txt.find('{'), txt.rfind('}')
    if i < 0 or j <= i: raise ValueError('respuesta ilegible')
    try: return json.loads(re.sub(r',\s*([}\]])', r'\1', txt[i:j + 1]))
    except Exception: raise ValueError('respuesta ilegible')
def gemini(cfg, partes):
    """Pide la nota a Gemini. Si el modelo está saturado (503/429) o no existe (404), prueba con otros modelos flash."""
    llave = os.environ.get('GEMINI_API_KEY', '').strip()
    if not llave: raise RuntimeError('Falta la llave GEMINI_API_KEY')
    cuerpo = json.dumps({'contents': [{'parts': partes}],
                         'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.2}}).encode()
    cab = {'Content-Type': 'application/json', 'x-goog-api-key': llave}
    base = 'https://generativelanguage.googleapis.com/v1beta/'
    # primero el modelo que ya respondió en esta corrida; así no se pierde tiempo con los que están sin cupo
    cola = ([MODELO_OK[0]] if MODELO_OK else []) + [os.environ.get('GEMINI_MODEL') or cfg['modelo_gemini']] + list(cfg.get('modelos_respaldo', []))
    probados, listado, ultimo = [], False, None
    while cola or not listado:
        if not cola:   # se acabaron los configurados: se pregunta a Google qué modelos flash hay
            listado = True
            try:
                lista = json.loads(http(base + 'models?pageSize=200', None, cab)).get('models', [])
                ok = [m['name'].split('/')[-1] for m in lista if 'generateContent' in m.get('supportedGenerationMethods', [])
                      and 'flash' in m['name'] and not re.search(r'image|tts|audio|live|embedding|robotics|computer', m['name'])]
                ok.sort(reverse=True); ok.sort(key=lambda n: ('lite' in n, 'preview' in n or 'exp' in n))   # primero los estables y más nuevos
                resto = [m for m in ok if m not in probados]
                cola = [m for m in resto if 'lite' not in m][:2] + [m for m in resto if 'lite' in m][:2]   # 2 normales + 2 livianos
            except Exception as e: aviso('no se pudo listar modelos:', str(e)[:120])
            continue
        modelo = cola.pop(0)
        if modelo in probados: continue
        probados.append(modelo)
        try:
            for vuelta in (1, 2):   # si la respuesta llega mal formada se pide una vez más
                r = http(f'{base}models/{modelo}:generateContent', cuerpo, cab, intentos=2, sin_espera=(429,))   # 429 = sin cupo: se pasa al siguiente
                try:
                    txt = json.loads(r)['candidates'][0]['content']['parts'][0]['text']
                    res = a_json(txt)
                    if not isinstance(res, dict): raise ValueError('respuesta ilegible')
                    break
                except (ValueError, KeyError, IndexError, TypeError):
                    if vuelta == 2: raise RuntimeError('respuesta ilegible del modelo ' + modelo)
                    time.sleep(3)
            if len(probados) > 1: aviso('respondió el modelo de respaldo', modelo)
            MODELO_OK[:] = [modelo]
            return res
        except RuntimeError as e:
            ultimo = e
            if not re.search(r'HTTP (404|429|500|503)', str(e)): raise
            aviso('modelo', modelo, 'no disponible ahora:', re.sub(r'\s+', ' ', str(e))[:110])
    raise ultimo or RuntimeError('Gemini sin modelos disponibles')

# ───────── Armado de una nota ─────────
def slug(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s if len(s) <= 70 else s[:70].rsplit('-', 1)[0]
def imagen_de(p):
    if p.get('media_type') == 'VIDEO': return p.get('thumbnail_url')
    if p.get('media_type') == 'CAROUSEL_ALBUM':
        h = (p.get('children') or {}).get('data') or [{}]
        return h[0].get('thumbnail_url') or h[0].get('media_url') or p.get('media_url')
    return p.get('media_url')

REGLA_VIDEO = 5   # versión de la regla para elegir el minuto; al subirla, las notas viejas se vuelven a emparejar
def candidatos(videos, fecha):
    """Emisiones con capítulos publicadas entre 3 días antes y día y medio después de la publicación
    (lo que sale en Instagram por la tarde suele tratarse en el noticiero de la mañana siguiente)."""
    return [v for v in videos if v.get('f') and v.get('caps')
            and -1.5 <= (fecha - datetime.fromisoformat(v['f'])).total_seconds() / 86400 <= 3]
def lista_capitulos(cand):
    return '\n'.join(f"- video_id {v['id']} · {v['t']} · publicado {v['f'][:10]}" + (f"\n  Resumen de la emisión: {v['d']}" if v.get('d') else '')
                     + ''.join(f"\n    {c['seg']} s · {c['t']}" for c in v['caps']) for v in cand) or '(ninguno)'
STOP = set('colombia colombiano colombianos velez manana politica gobierno presidente nacional pais programa segun para este esta como tras desde sobre entre ante video noticia noticias economia mundo deportes hoy ayer tambien'.split())
def norm(t):
    t = unicodedata.normalize('NFKD', t or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()
def entidades(texto):
    """Nombres propios y siglas del texto de la nota (sin hashtags): la base para comprobar que el capítulo habla de lo mismo."""
    texto = re.sub(r'#\S+', ' ', texto or '')
    pal = re.findall(r'\b[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü]{3,}\b|\b[A-ZÁÉÍÓÚÑ]{3,}\b', texto)
    return {norm(w) for w in pal} - STOP
def valida_video(cand, vid, seg, texto_nota='', evidencia=''):
    """Se acepta el video solo si: 1) el video y el segundo existen en la lista que recibió el modelo;
    2) la frase de evidencia está copiada tal cual del resumen o de los capítulos de esa emisión;
    3) esa frase y el título del capítulo comparten al menos dos nombres propios con la nota."""
    v = next((x for x in cand if x['id'] == str(vid or '')), None)
    if not v: return '', 0, '', ''
    try: seg = int(seg or 0)
    except Exception: seg = 0
    c = next((c for c in v['caps'] if c['seg'] == seg), None)
    if not c: return '', 0, '', ''          # sin capítulo exacto no hay video: nada de arrancar desde el principio
    fuente = norm(v.get('d', '') + ' ' + ' '.join(x['t'] for x in v['caps']))
    ev = norm(evidencia)
    if len(ev) < 12 or ev not in fuente: return '', 0, '', ''
    donde = set((ev + ' ' + norm(c['t'])).split())
    propios = entidades(texto_nota) & donde                                   # nombres propios en común
    largas = {w for w in norm(re.sub(r'#\S+', ' ', texto_nota)).split() if len(w) >= 5} - STOP
    palabras = largas & donde                                                 # palabras de peso en común
    etiquetas = {norm(h).replace(' ', '') for h in re.findall(r'#(\w+)', texto_nota)}
    seccion = norm(c['t'].split(':')[0]).replace(' ', '') in etiquetas        # la publicación nombra la sección o el analista del capítulo
    if not (seccion or len(propios) >= 2 or len(palabras) >= 3): return '', 0, '', ''
    return v['id'], c['seg'], c['t'], v['t']

PROMPT_VIDEO = """Eres editor de B12 Radio. Te doy una nota ya publicada y, de cada emisión de «Vélez por la Mañana», su resumen y sus capítulos (segundo · tema).
Decide si en alguna emisión se habló de la noticia de la nota. Apóyate en el resumen de la emisión para saber qué se trató y elige el capítulo donde cae ese tema.
Solo vale si el resumen o el capítulo mencionan el mismo hecho o la misma persona o entidad principal de la nota. Un tema parecido no basta. Ante la duda, responde vacío.
Si varias emisiones lo trataron, elige la más cercana después de la publicación.
Si la publicación nombra una sección o un analista del programa, prefiere el capítulo de esa sección o analista.
En "evidencia" copia tal cual, palabra por palabra, la frase del resumen donde se menciona ese hecho (si el resumen no lo menciona, el título del capítulo).
Responde solo JSON: {"video_id": "", "video_seg": 0, "evidencia": ""}
"""
def empareja(cfg, nota, cand):
    texto = (PROMPT_VIDEO + f"\nNOTA\nTitular: {nota['titular']}\nLead: {nota['lead']}\nTexto original de Instagram:\n\"\"\"\n{nota.get('pie') or ' '.join(nota['cuerpo'])}\n\"\"\"\n"
             f"\nEMISIONES Y CAPÍTULOS:\n{lista_capitulos(cand)}\n")
    r = gemini(cfg, [{'text': texto}])
    return valida_video(cand, r.get('video_id'), r.get('video_seg'), nota['titular'] + ' ' + (nota.get('pie') or ''), r.get('evidencia') or '')

def redacta(cfg, p, videos, notas, respuestas=None):
    tz = timezone(timedelta(hours=cfg['zona_horaria_utc']))
    fecha = datetime.fromisoformat(p['timestamp'].replace('+0000', '+00:00').replace('Z', '+00:00'))
    cand = candidatos(videos, fecha)
    lv = lista_capitulos(cand)
    recientes = sorted([n for n in notas.values() if n.get('estado') == 'publicada'], key=lambda n: n['fecha'], reverse=True)[:40]
    ln = '\n'.join(f"- {n['slug']} · {n['titular']} · {', '.join(n['etiquetas'])}" for n in recientes) or '(ninguna)'
    texto = (PROMPT + f"\nFECHA DE LA PUBLICACIÓN: {fecha.astimezone(tz):%Y-%m-%d %H:%M} (hora de Colombia)\n"
             f"\nTEXTO DE LA PUBLICACIÓN DE INSTAGRAM:\n\"\"\"\n{p.get('caption') or '(sin texto)'}\n\"\"\"\n"
             f"\nVIDEOS DEL PROGRAMA Y SUS CAPÍTULOS (segundo · tema):\n{lv}\n\nNOTAS YA PUBLICADAS:\n{ln}\n")
    partes = [{'text': texto}]
    img_bytes = None
    u = imagen_de(p)
    if u:
        try:
            img_bytes = http(u, binario=True)
            partes.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(img_bytes).decode()}})
        except Exception as e: aviso('imagen sin descargar:', e)
    r = (respuestas or {}).get(p['id']) if respuestas is not None else gemini(cfg, partes)
    if r is None: raise RuntimeError('sin respuesta de prueba para ' + p['id'])
    base = {'ig_id': p['id'], 'ig_url': p.get('permalink', ''), 'ig_tipo': p.get('media_type', ''), 'fecha': fecha.isoformat(), 'pie': (p.get('caption') or '')[:3000],
            'huella': hashlib.sha1((p.get('caption') or '').encode()).hexdigest()[:12], 'creada': datetime.now(timezone.utc).isoformat()}
    if not r.get('publicar'):
        return dict(base, estado='omitida', motivo=str(r.get('motivo', ''))[:200]), None
    # ── validación: nada que el modelo no pueda respaldar con la lista que recibió ──
    titular = re.sub(r'\s+', ' ', str(r.get('titular', ''))).strip().rstrip('.')
    cuerpo = [re.sub(r'\s+', ' ', x).strip() for x in r.get('cuerpo', []) if isinstance(x, str) and x.strip()]
    if len(titular) < 15 or not cuerpo: return dict(base, estado='omitida', motivo='respuesta incompleta del modelo'), None
    vid, seg, cap, vtit = valida_video(cand, r.get('video_id'), r.get('video_seg'), titular + ' ' + (p.get('caption') or ''), r.get('video_evidencia') or '')
    validas = {n['slug'] for n in recientes}
    s = slug(titular) + '-' + hashlib.sha1(p['id'].encode()).hexdigest()[:5]
    seccion = r.get('seccion') if r.get('seccion') in sitio.SECCIONES else 'colombia'
    nota = dict(base, estado='retenida' if (r.get('sensible') and cfg.get('retener_sensibles')) else 'publicada',
                slug=s, tipo=r.get('tipo') if r.get('tipo') in ('noticia', 'analisis', 'opinion') else 'noticia', seccion=seccion,
                titular=titular[:120], lead=re.sub(r'\s+', ' ', str(r.get('lead', ''))).strip()[:320], cuerpo=cuerpo[:8],
                etiquetas=[str(e).lower().strip()[:40] for e in r.get('etiquetas', [])][:5],
                video_id=vid, video_seg=seg, video_cap=cap, video_titulo=vtit, video_regla=REGLA_VIDEO, videos_vistos=sorted(x['id'] for x in cand),
                relacionadas=[x for x in r.get('relacionadas', []) if x in validas][:3], sensible=bool(r.get('sensible')), imagen='')
    return nota, img_bytes

def corre(args):
    cfg = lee(ruta('config.json'), {})
    notas = lee(ruta('datos', 'notas.json'), {})
    estado = lee(ruta('datos', 'estado.json'), {})
    respuestas = lee(args.respuestas, None) if args.respuestas else None
    if args.muestra: pubs = lee(args.muestra, [])
    else:
        faltan = [k for k in ('GEMINI_API_KEY', 'IG_TOKEN') if not os.environ.get(k, '').strip()]
        if faltan == ['IG_TOKEN']:
            # Ensayo: ya hay llave de Gemini pero aún no de Instagram → Gemini redacta las publicaciones de muestra.
            aviso('ENSAYO: sin IG_TOKEN todavía; Gemini redacta las publicaciones de prueba/publicaciones.json')
            args.muestra = ruta('prueba', 'publicaciones.json'); estado['ensayo'] = True; estado.pop('esperando_llaves', None)
            pubs = lee(args.muestra, [])
        elif faltan:   # todavía sin llaves: no es un error, solo se arma el sitio con lo que haya
            aviso('faltan llaves:', ', '.join(faltan), '→ no se leen publicaciones todavía')
            estado['esperando_llaves'] = faltan; guarda(ruta('datos', 'estado.json'), estado)
            guarda(ruta('datos', 'notas.json'), notas); sitio.construye(cfg, notas, ruta('docs')); return
        else:
            estado.pop('esperando_llaves', None)
            if estado.pop('ensayo', None):   # al conectar Instagram se borran las notas del ensayo
                notas.clear(); aviso('Instagram conectado: se descartan las notas del ensayo')
            renueva_token(estado); pubs = instagram(cfg)
    aviso(len(pubs), 'publicaciones leídas de Instagram')
    videos = lee(args.videos, []) if args.videos else videos_programa(cfg)
    aviso(len(videos), 'videos del programa;', sum(1 for v in videos if v['caps']), 'con capítulos')
    ids = {p['id'] for p in pubs}
    # 1) lo que se borró en Instagram se retira del sitio
    if pubs and not args.muestra:
        mas_vieja = min(p['timestamp'] for p in pubs)[:19]
        for n in notas.values():
            if n['ig_id'] not in ids and n['fecha'][:19] > mas_vieja and n.get('estado') == 'publicada':
                n['estado'] = 'retirada'; aviso('retirada (ya no está en Instagram):', n.get('titular'))
    # 2) notas nuevas, o texto corregido en Instagram
    hechas, fallo = 0, ''
    for p in sorted(pubs, key=lambda p: p['timestamp']):
        if hechas >= cfg['max_notas_por_corrida']: break
        pie = p.get('caption') or ''
        if cfg['etiqueta_para_no_publicar'].lower() in pie.lower():
            if p['id'] in notas and notas[p['id']].get('estado') == 'publicada': notas[p['id']]['estado'] = 'retirada'
            continue
        vieja = notas.get(p['id'])
        huella = hashlib.sha1(pie.encode()).hexdigest()[:12]
        if vieja and vieja.get('huella') == huella: continue
        try:
            nota, img = redacta(cfg, p, videos, notas, respuestas)
        except Exception as e:
            msg = re.sub(r'\s+', ' ', str(e))[:300]; aviso('no se pudo redactar', p['id'], '→', msg)
            if 'ilegible' in msg:   # esta publicación se salta; a la tercera vez se descarta para no trancar la fila
                il = estado.setdefault('ilegibles', {}); il[p['id']] = il.get(p['id'], 0) + 1
                if il[p['id']] >= 3:
                    notas[p['id']] = {'ig_id': p['id'], 'ig_url': p.get('permalink', ''), 'ig_tipo': p.get('media_type', ''), 'fecha': p['timestamp'].replace('+0000', '+00:00'),
                                      'huella': huella, 'estado': 'omitida', 'motivo': 'El modelo no devolvió una nota legible en tres intentos.', 'pie': pie[:3000]}
                continue
            fallo = msg
            break
        nota['huella'] = huella
        if vieja and vieja.get('slug') and nota.get('estado') == 'publicada': nota['slug'] = vieja['slug']; nota['creada'] = vieja.get('creada', nota['creada'])
        if img and nota.get('estado') != 'omitida':
            os.makedirs(ruta('docs', 'img'), exist_ok=True)
            with open(ruta('docs', 'img', p['id'] + '.jpg'), 'wb') as f: f.write(img)
            nota['imagen'] = 'img/' + p['id'] + '.jpg'
        notas[p['id']] = nota; hechas += 1
        aviso(nota['estado'], '·', nota.get('titular') or nota.get('motivo'))
        if respuestas is None: time.sleep(cfg['pausa_entre_notas_seg'])
    # 3) segunda pasada: notas recientes sin video cuando ya salió una emisión nueva (o escritas con una regla anterior)
    if respuestas is None and not fallo:
        ahora, pasadas = datetime.now(timezone.utc), 0
        for n in sorted(notas.values(), key=lambda n: n.get('fecha', ''), reverse=True):
            if pasadas >= cfg.get('max_emparejes_por_corrida', 14): break
            if n.get('estado') != 'publicada': continue
            f = datetime.fromisoformat(n['fecha'])
            if (ahora - f).total_seconds() > 4 * 86400: continue
            cand = candidatos(videos, f); ids = sorted(x['id'] for x in cand)
            vieja_regla = n.get('video_regla', 0) < REGLA_VIDEO
            if not cand or (not vieja_regla and (n.get('video_id') or n.get('videos_vistos') == ids)): continue
            try:
                vid, seg, cap, vtit = empareja(cfg, n, cand)
            except Exception as e:
                aviso('no se pudo emparejar con el programa:', re.sub(r'\s+', ' ', str(e))[:160]); break
            n.update(video_id=vid, video_seg=seg, video_cap=cap, video_titulo=vtit, video_regla=REGLA_VIDEO, videos_vistos=ids)
            pasadas += 1
            aviso('minuto del programa ·', (f'{seg} s «{cap}»' if vid else 'no se trató'), '·', n['titular'][:70])
            time.sleep(4)
    estado['ultima_corrida'] = datetime.now(timezone.utc).isoformat()
    estado['fallos_seguidos'] = estado.get('fallos_seguidos', 0) + 1 if (fallo and not hechas) else 0
    if fallo: estado['ultimo_fallo_gemini'] = f"{estado['ultima_corrida'][:16]} · {fallo}"
    guarda(ruta('datos', 'notas.json'), notas); guarda(ruta('datos', 'estado.json'), estado)
    n = sitio.construye(cfg, notas, ruta('docs'))
    aviso('sitio armado:', n, 'notas publicadas;', hechas, 'procesadas en esta corrida')
    if estado['fallos_seguidos'] >= 6: raise RuntimeError(f"Gemini lleva {estado['fallos_seguidos']} corridas sin responder: " + fallo)

if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('--muestra', help='archivo JSON con publicaciones (prueba sin Instagram)')
    a.add_argument('--respuestas', help='archivo JSON con respuestas ya escritas (prueba sin Gemini)')
    a.add_argument('--videos', help='archivo JSON con videos y capítulos (prueba sin YouTube)')
    try:
        corre(a.parse_args())
    except Exception as err:
        # Se anota el error y solo se marca la corrida como fallida una vez cada 12 horas,
        # para que GitHub avise por correo sin llenar el buzón cada media hora.
        est = lee(ruta('datos', 'estado.json'), {})
        ahora = datetime.now(timezone.utc)
        est['ultimo_error'] = f'{ahora:%Y-%m-%d %H:%M} UTC · {err}'[:400]
        ult = est.get('alerta_enviada')
        avisar = not ult or (ahora - datetime.fromisoformat(ult)).total_seconds() > 12 * 3600
        if avisar: est['alerta_enviada'] = ahora.isoformat()
        guarda(ruta('datos', 'estado.json'), est)
        aviso('ERROR:', err)
        try: sitio.construye(lee(ruta('config.json'), {}), lee(ruta('datos', 'notas.json'), {}), ruta('docs'))
        except Exception as e2: aviso('sitio sin rearmar:', e2)
        sys.exit(1 if avisar else 0)
