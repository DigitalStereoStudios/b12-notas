"""Arma las páginas del sitio de notas (HTML estático) a partir de datos/notas.json."""
import os, json, re, html, shutil
from datetime import datetime, timezone, timedelta

SECCIONES = {'colombia': ('Colombia', '#1A8FE3'), 'mundo': ('Mundo', '#0B6BC2'), 'economia': ('Economía', '#B7791F'),
             'deportes': ('Deportes', '#0E9F7E'), 'tecnologia': ('Tecnología', '#7C3AED'), 'entretenimiento': ('Entretenimiento', '#E11D48')}
MESES = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
e = lambda s: html.escape(str(s or ''), quote=True).replace(' %', '&nbsp;%')

CSS = """
:root{--tinta:#14171c;--gris:#5c6470;--suave:#8a919c;--linea:#e4e7ec;--fondo:#fff;--papel:#f6f7f9;--azul:#1A8FE3;--sec:#1A8FE3}
@media(prefers-color-scheme:dark){:root{--tinta:#eef0f3;--gris:#b3bac4;--suave:#8d95a1;--linea:#2a2f38;--fondo:#12151a;--papel:#191d24}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--fondo);color:var(--tinta);font:17px/1.65 Poppins,-apple-system,"Segoe UI",system-ui,sans-serif}
a{color:inherit}img{max-width:100%;display:block}
.barra{border-bottom:1px solid var(--linea);position:sticky;top:0;background:var(--fondo);z-index:5}
.barra div{max-width:1080px;margin:0 auto;padding:12px 20px;display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.marca{font:800 20px/1 Poppins,sans-serif;text-decoration:none;letter-spacing:-.02em}
.marca b{color:var(--azul)}
.barra nav{display:flex;gap:16px;font-size:13px;font-weight:600;margin-left:auto;flex-wrap:wrap}
.barra nav a{text-decoration:none;color:var(--gris)}.barra nav a:hover{color:var(--azul)}
.vivo{background:#E11D48;color:#fff!important;padding:5px 12px;border-radius:99px}
main{max-width:1080px;margin:0 auto;padding:0 20px 60px}
.prueba{background:#FFF4D6;color:#5c4400;font-size:13px;text-align:center;padding:7px 14px}
article{max-width:720px;margin:0 auto;padding-top:34px}
.ante{font-size:12.5px;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--sec);text-decoration:none}
.tipo{font-size:12px;font-weight:600;color:var(--gris);border:1px solid var(--linea);border-radius:99px;padding:2px 10px;margin-left:10px}
h1{font:800 clamp(28px,4.8vw,42px)/1.14 Poppins,sans-serif;letter-spacing:-.025em;margin:12px 0 16px;text-wrap:balance}
.lead{font-size:20px;line-height:1.5;color:var(--gris);margin:0 0 18px}
.firma{font-size:13.5px;color:var(--suave);padding:12px 0;border-top:1px solid var(--linea);border-bottom:1px solid var(--linea);display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
.foto{margin:24px auto 6px;max-width:520px}.foto img{width:100%;border-radius:6px;background:var(--papel)}
.sinfoto{aspect-ratio:16/9;border-radius:6px;background:var(--papel);border:1px dashed var(--linea);display:grid;place-items:center;color:var(--suave);font-size:14px;text-align:center;padding:20px}
.pie{font-size:12.5px;color:var(--suave)}
.cuerpo p{margin:0 0 20px}
.lea{border-left:3px solid var(--sec);padding:4px 0 4px 16px;margin:6px 0 24px;font-size:15.5px}
.lea span{display:block;font-size:11.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--suave)}
.lea a{font-weight:600;text-decoration:none}.lea a:hover{color:var(--azul)}
.momento{margin:34px 0;background:var(--papel);border-radius:10px;padding:18px}
.momento h2{font:700 13px/1.3 Poppins,sans-serif;letter-spacing:.08em;text-transform:uppercase;margin:0 0 4px;color:var(--sec)}
.momento p{margin:0 0 12px;font-size:14.5px;color:var(--gris)}
.v169{position:relative;padding-top:56.25%;border-radius:8px;overflow:hidden;background:#000}
.v169 iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.temas{display:flex;gap:8px;flex-wrap:wrap;margin:26px 0}
.temas a{font-size:13px;text-decoration:none;border:1px solid var(--linea);border-radius:99px;padding:5px 13px;color:var(--gris)}
.temas a:hover{border-color:var(--azul);color:var(--azul)}
.compartir{display:flex;gap:10px;flex-wrap:wrap;margin:22px 0}
.compartir a,.compartir button{font:600 13px Poppins,sans-serif;border:1px solid var(--linea);background:none;color:var(--tinta);border-radius:8px;padding:8px 14px;text-decoration:none;cursor:pointer}
.aviso{font-size:12.5px;color:var(--suave);border-top:1px solid var(--linea);padding-top:14px;margin-top:26px}
.mas{max-width:720px;margin:44px auto 0}
.mas h2,.titulo-sec{font:800 23px/1.2 Poppins,sans-serif;letter-spacing:-.02em;margin:0 0 16px;padding-bottom:10px;border-bottom:2px solid var(--tinta)}
.fila{display:grid;grid-template-columns:96px 1fr;align-items:center;gap:16px;padding:14px 0;border-bottom:1px solid var(--linea);text-decoration:none}
.fila img,.fila .sinfoto{width:96px;height:120px;object-fit:cover;object-position:top;border-radius:5px;aspect-ratio:auto;font-size:11px;padding:6px}
.fila b{font:700 16px/1.32 Poppins,sans-serif;letter-spacing:-.01em;display:block}.fila:hover b{color:var(--azul)}
.fila small{color:var(--suave);font-size:12.5px}
.cta{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:40px auto 0;max-width:720px}
.cta a{border:1px solid var(--linea);border-radius:10px;padding:14px 16px;text-decoration:none;font-size:14px}
.cta b{display:block;font-size:15px}.cta a:hover{border-color:var(--azul)}
.portada{padding-top:30px}.rej{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:26px}
.tarj{text-decoration:none;display:block}.tarj img,.tarj .sinfoto{aspect-ratio:4/5;object-fit:cover;object-position:top;width:100%;border-radius:6px;margin-bottom:10px}
.tarj b{font:700 19px/1.27 Poppins,sans-serif;letter-spacing:-.015em;display:block;margin:4px 0 6px}.tarj:hover b{color:var(--azul)}
.tarj p{margin:0;font-size:14.5px;color:var(--gris);line-height:1.5}
.anuncio{max-width:720px;margin:26px auto;min-height:0}
footer{border-top:1px solid var(--linea);padding:26px 20px;text-align:center;font-size:13px;color:var(--suave)}
@media(max-width:560px){body{font-size:16.5px}.fila{grid-template-columns:80px 1fr}.fila img,.fila .sinfoto{width:80px;height:100px}.lead{font-size:18px}}
"""

def fecha_larga(iso, tz):
    d = datetime.fromisoformat(iso).astimezone(tz)
    h = d.strftime('%I:%M').lstrip('0') + (' a. m.' if d.hour < 12 else ' p. m.')
    return f'{d.day} de {MESES[d.month - 1]} de {d.year} · {h}'
def slug_tema(t):
    import unicodedata
    s = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')

def img_html(n, r, cls=''):
    if n.get('imagen'): return f'<img src="{r}{e(n["imagen"])}" alt="{e(n["titular"])}" loading="lazy">'
    return '<div class="sinfoto">Imagen de la publicación de Instagram</div>'

def pagina(cfg, r, titulo, desc, cuerpo, extra_head='', color='#1A8FE3'):
    ads = (f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={e(cfg["adsense_cliente"])}" crossorigin="anonymous"></script>'
           if cfg.get('adsense_cliente') else '')
    prueba = '<div class="prueba">Sitio de prueba · todavía no está enlazado desde b12radio.com</div>' if cfg.get('modo_prueba') else ''
    noindex = '' if cfg.get('indexar') else '<meta name="robots" content="noindex">'   # hasta decidir la dirección definitiva
    nav = ''.join(f'<a href="{r}seccion/{k}/">{v[0]}</a>' for k, v in SECCIONES.items() if k in cfg.get('_secciones_vivas', ()))
    return f"""<!doctype html><html lang="es-CO"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(titulo)}</title><meta name="description" content="{e(desc)}">{noindex}
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{r}estilo.css"><link rel="alternate" type="application/rss+xml" title="{e(cfg['sitio_nombre'])}" href="{r}rss.xml">
{extra_head}{ads}</head><body style="--sec:{color}">{prueba}
<header class="barra"><div><a class="marca" href="{r}"><b>B12</b> Radio</a>
<nav>{nav}<a href="{e(cfg['url_portal'])}">Portal</a><a class="vivo" href="{e(cfg['youtube_suscribir'])}">En vivo 7 a. m.</a></nav></div></header>
<main>{cuerpo}</main>
<footer>{e(cfg['sitio_nombre'])} · {e(cfg['sitio_lema'])} · <a href="{e(cfg['url_portal'])}">b12radio.com</a></footer></body></html>"""

def relacionadas(n, pubs, por_slug):
    vistos, out = {n['slug']}, []
    for s in n.get('relacionadas', []):
        if s in por_slug and s not in vistos: out.append(por_slug[s]); vistos.add(s)
    mis = set(n['etiquetas'])
    cand = sorted(((len(mis & set(o['etiquetas'])) * 10 + (o['seccion'] == n['seccion']), o['fecha'], o) for o in pubs if o['slug'] not in vistos),
                  key=lambda x: (x[0], x[1]), reverse=True)
    for pts, _, o in cand:
        if len(out) >= 4 or pts < 1: break
        out.append(o)
    return out

def construye(cfg, notas, salida):
    tz = timezone(timedelta(hours=cfg['zona_horaria_utc']))
    base = cfg.get('url_base', '').rstrip('/')
    pubs = sorted([n for n in notas.values() if n.get('estado') == 'publicada'], key=lambda n: n['fecha'], reverse=True)
    por_slug = {n['slug']: n for n in pubs}
    cfg = dict(cfg, _secciones_vivas={n['seccion'] for n in pubs})
    for d in ('nota', 'tema', 'seccion'): shutil.rmtree(os.path.join(salida, d), ignore_errors=True)
    def escribe(rel, txt):
        p = os.path.join(salida, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as f: f.write(txt)
    escribe('estilo.css', CSS); escribe('.nojekyll', '')
    fila = lambda o, r: (f'<a class="fila" href="{r}nota/{o["slug"]}/">{img_html(o, r)}<span><small>{SECCIONES[o["seccion"]][0]} · {fecha_larga(o["fecha"], tz)}</small>'
                         f'<b>{e(o["titular"])}</b></span></a>')
    tarj = lambda o, r: (f'<a class="tarj" href="{r}nota/{o["slug"]}/">{img_html(o, r)}<span class="ante" style="color:{SECCIONES[o["seccion"]][1]}">{SECCIONES[o["seccion"]][0]}</span>'
                         f'<b>{e(o["titular"])}</b><p>{e(o["lead"])}</p></a>')
    anuncio = '<div class="anuncio"><ins class="adsbygoogle" style="display:block" data-ad-format="auto" data-full-width-responsive="true"></ins><script>(adsbygoogle=window.adsbygoogle||[]).push({})</script></div>' if cfg.get('adsense_cliente') else ''
    temas = {}
    for n in pubs:
        r = '../../'; sec, color = SECCIONES[n['seccion']]
        rel = relacionadas(n, pubs, por_slug)
        url = f'{base}/nota/{n["slug"]}/' if base else ''
        parr = [f'<p>{e(x)}</p>' for x in n['cuerpo']]
        if rel: parr.insert(min(2, len(parr)), f'<p class="lea"><span>Lea también</span><a href="{r}nota/{rel[0]["slug"]}/">{e(rel[0]["titular"])}</a></p>')
        if anuncio and len(parr) > 4: parr.insert(4, anuncio)
        video = ''
        if n.get('video_id'):
            ini = f'?start={n["video_seg"]}' if n.get('video_seg') else ''
            m, s = divmod(n.get('video_seg', 0), 60); h, m = divmod(m, 60)
            marca = (f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}')
            txt = (f'El tema se trató en la emisión desde el minuto {marca}: «{e(n["video_cap"])}».' if n.get('video_seg') else f'{e(n["video_titulo"])}')
            video = (f'<section class="momento"><h2>Así se contó en Vélez por la Mañana</h2><p>{txt}</p><div class="v169">'
                     f'<iframe src="https://www.youtube-nocookie.com/embed/{e(n["video_id"])}{ini}" title="{e(n["video_titulo"])}" loading="lazy" allow="accelerometer; encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe></div></section>')
        chips = ''.join(f'<a href="{r}tema/{slug_tema(t)}/">{e(t)}</a>' for t in n['etiquetas'])
        for t in n['etiquetas']: temas.setdefault(t, []).append(n)
        tipo = {'analisis': 'Análisis', 'opinion': 'Opinión'}.get(n['tipo'])
        comp = ''
        if url:
            q = lambda s: __import__('urllib.parse').parse.quote(s, safe='')
            comp = (f'<div class="compartir"><a href="https://wa.me/?text={q(n["titular"] + " " + url)}">WhatsApp</a><a href="https://x.com/intent/tweet?text={q(n["titular"])}&url={q(url)}">X</a>'
                    f'<a href="https://www.facebook.com/sharer/sharer.php?u={q(url)}">Facebook</a><button onclick="navigator.clipboard.writeText(location.href);this.textContent=\'Enlace copiado\'">Copiar enlace</button></div>')
        ld = {'@context': 'https://schema.org', '@type': 'NewsArticle', 'headline': n['titular'], 'description': n['lead'], 'datePublished': n['fecha'],
              'dateModified': n.get('creada', n['fecha']), 'inLanguage': 'es-CO', 'articleSection': sec, 'keywords': ', '.join(n['etiquetas']),
              'author': {'@type': 'Organization', 'name': 'Vélez por la Mañana'}, 'publisher': {'@type': 'Organization', 'name': cfg['sitio_nombre']}}
        if base and n.get('imagen'): ld['image'] = [f'{base}/{n["imagen"]}']
        if url: ld['mainEntityOfPage'] = url
        og = (f'<meta property="og:type" content="article"><meta property="og:title" content="{e(n["titular"])}"><meta property="og:description" content="{e(n["lead"])}">'
              f'<meta name="twitter:card" content="summary_large_image">'
              + (f'<link rel="canonical" href="{e(url)}"><meta property="og:url" content="{e(url)}">' if url else '')
              + (f'<meta property="og:image" content="{e(base)}/{e(n["imagen"])}">' if base and n.get('imagen') else '')
              + f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>')
        mas = ('<section class="mas"><h2>Lea también</h2>' + ''.join(fila(o, r) for o in rel[:4]) + '</section>') if rel else ''
        cta = (f'<div class="cta"><a href="{e(cfg["newsletter"])}"><b>El boletín de Vélez</b>Lo importante del día en su correo</a>'
               f'<a href="{e(cfg["youtube_suscribir"])}"><b>Suscríbase en YouTube</b>En vivo de lunes a viernes, 7 a. m.</a>'
               f'<a href="https://open.spotify.com/show/{e(cfg["spotify_show"])}"><b>Escuche el pódcast</b>Cada emisión en Spotify</a></div>')
        cuerpo = (f'<article><a class="ante" href="{r}seccion/{n["seccion"]}/">{sec}</a>' + (f'<span class="tipo">{tipo}</span>' if tipo else '')
                  + f'<h1>{e(n["titular"])}</h1><p class="lead">{e(n["lead"])}</p>'
                  f'<div class="firma"><span>Redacción B12 · con información de Vélez por la Mañana</span><time datetime="{e(n["fecha"])}">{fecha_larga(n["fecha"], tz)}</time></div>'
                  f'<figure class="foto">{img_html(n, r)}</figure><p class="pie">Publicado primero en <a href="{e(n["ig_url"])}">el Instagram de Vélez por la Mañana</a>.</p>'
                  f'<div class="cuerpo">{"".join(parr)}</div>{video}<div class="temas">{chips}</div>{comp}'
                  + (f'<p class="aviso">{e(cfg["aviso_ia"])}</p>' if cfg.get('aviso_ia') else '') + f'</article>{anuncio}{mas}{cta}')
        escribe(f'nota/{n["slug"]}/index.html', pagina(cfg, r, n['titular'] + ' | ' + cfg['sitio_nombre'], n['lead'], cuerpo, og, color))
    # portada, secciones y temas
    def lista(titulo, items, r, desc):
        return pagina(cfg, r, titulo + ' | ' + cfg['sitio_nombre'], desc,
                      f'<section class="portada"><h1 class="titulo-sec">{e(titulo)}</h1><div class="rej">{"".join(tarj(o, r) for o in items[:60]) or '<p>Todavía no hay notas publicadas.</p>'}</div></section>')
    escribe('index.html', lista('Últimas noticias', pubs, '', cfg['sitio_lema']))
    for k, (nombre, _) in SECCIONES.items():
        it = [n for n in pubs if n['seccion'] == k]
        if it: escribe(f'seccion/{k}/index.html', lista(nombre, it, '../../', f'Noticias de {nombre} en {cfg["sitio_nombre"]}'))
    for t, it in temas.items():
        escribe(f'tema/{slug_tema(t)}/index.html', lista(t.capitalize(), it, '../../', f'Todo sobre {t} en {cfg["sitio_nombre"]}'))
    # alimentación para la portada de b12radio.com (misma forma que usa el portal) + RSS + mapa del sitio
    feed = [{'id': n['slug'], 't': n['titular'], 'd': n['lead'], 'img': (f'{base}/{n["imagen"]}' if n.get('imagen') else ''), 'link': f'{base}/nota/{n["slug"]}/',
             'dt': n['fecha'], 'src': cfg['sitio_nombre'], 'cat': n['seccion'], 'video': n.get('video_id', ''), 'seg': n.get('video_seg', 0)} for n in pubs[:80]]
    escribe('notas.json', json.dumps(feed, ensure_ascii=False))
    if base:
        urls = [base + '/'] + [f'{base}/nota/{n["slug"]}/' for n in pubs]
        escribe('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(f'<url><loc>{e(u)}</loc></url>' for u in urls) + '</urlset>')
        escribe('robots.txt', (f'User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n' if cfg.get('indexar') else 'User-agent: *\nDisallow: /\n'))
        items = ''.join(f'<item><title>{e(n["titular"])}</title><link>{base}/nota/{n["slug"]}/</link><guid>{base}/nota/{n["slug"]}/</guid><description>{e(n["lead"])}</description>'
                        f'<pubDate>{datetime.fromisoformat(n["fecha"]).strftime("%a, %d %b %Y %H:%M:%S +0000")}</pubDate></item>' for n in pubs[:40])
        escribe('rss.xml', f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{e(cfg["sitio_nombre"])}</title><link>{base}/</link><description>{e(cfg["sitio_lema"])}</description>{items}</channel></rss>')
    return len(pubs)
