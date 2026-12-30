#!/usr/bin/env python3
"""bucle: el mapa de tu rutina de escritura, guardado en texto plano en git.

Uso:
  python3 herramientas/bucle.py            abre el mapa en el navegador
  python3 herramientas/bucle.py --no-abrir solo arranca el servidor y da la dirección
  python3 herramientas/bucle.py --puerto 8800

En Windows: python herramientas\\bucle.py

Arranca un servidor pequeño en este equipo (solo accesible desde él) y abre
el mapa en http://localhost:8765. Todo lo que cambies en la página se escribe
al momento en dos ficheros de academic-writing/notas/:

  bucle.md             los elementos de la rutina, su estado y tu nota
  revision-semanal.md  lo que marcas cada semana

Son texto: puedes editarlos también en Neovim o en Markor. Cuando termines,
cierra con Ctrl-C y ejecuta aldia para que lleguen a los demás equipos.
Solo usa Python 3.8 o posterior, sin nada más.
"""
import datetime as dt
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NOTAS = REPO / "notas"
BUCLE = NOTAS / "bucle.md"
SEMANAL = NOTAS / "revision-semanal.md"
CHECKIN = REPO / "registro-checkin.md"
PUERTO = 8765

ANILLOS = [
    ("sesion", "Cada sesión"),
    ("semana", "Cada semana"),
    ("largo", "Mes y trimestre"),
]
ESTADOS = ["uso", "prueba", "propuesto", "fuera"]

# id, anillo, corto (para el mapa), nombre, estado inicial, qué, por qué
CATALOGO = [
    ("aldia1", "sesion", "aldia", "aldia al empezar", "uso",
     "Traer lo escrito en otros equipos antes de tocar nada.",
     "Cada sesión empieza desde la última versión: sin conflictos ni trabajo perdido."),
    ("leer", "sesion", "Leer Siguiente", "Leer solo la línea Siguiente y el último párrafo", "propuesto",
     "Abrir la pieza y leer dos cosas: la línea que empieza por Siguiente: y el último párrafo escrito.",
     "Releer el borrador entero es revisar, y deja entrar al crítico antes de la primera frase."),
    ("borrador", "sesion", ":Borrador", ":Borrador, solo hacia delante", "propuesto",
     "Temporizador en marcha (Space b para 25 minutos, :Borrador 45 para más). Escribir desde la siguiente afirmación del esquema; los huecos, [XXX: …]; las citas que faltan, [@?].",
     "Separa redactar de juzgar; un dato que falta nunca para la sesión."),
    ("parar", "sesion", "Parar a media frase", "Parar cuando acaba el tiempo, aunque sea a media frase", "propuesto",
     "Al acabar el tiempo, dejarlo donde sabes cómo sigue.",
     "La siguiente sesión empieza fácil porque las palabras ya están en la cabeza."),
    ("siguiente", "sesion", "Siguiente:", "Escribir la línea Siguiente", "propuesto",
     "Al final del fichero: Siguiente: por dónde empezar la próxima vez, en concreto.",
     "Quita la página en blanco a la próxima sesión: un plan si-entonces en una línea."),
    ("aldia2", "sesion", "aldia otra vez", "aldia al terminar", "uso",
     "Guardar y subir, con un mensaje si quieres.",
     "El trabajo queda a salvo y llega a todos los demás equipos."),
    ("checkin", "sesion", "checkin 19:35", "checkin por la tarde", "uso",
     "Dos respuestas honestas los días laborables: si escribiste y qué está vivo. Sin rachas, a propósito.",
     "Un registro sin veredicto: un «no» es información, no un fracaso."),
    ("borrador3", "semana", "Redactar ×3", "Redactar lunes, miércoles y viernes a las 8:00, antes del correo", "prueba",
     "45–60 minutos con la pieza en curso, desde su esquema, reservados como una reunión.",
     "Lo que comparten los académicos productivos es el tiempo protegido, más que escribir a diario."),
    ("cortos", "semana", "Ratos cortos ×2", "Dos ratos cortos en huecos entre reuniones", "propuesto",
     "25–30 minutos revisando una sección o pasando notas a un esquema.",
     "Aprovecha los huecos de la semana en vez de esperar días vacíos."),
    ("lectura", "semana", "Lectura jueves", "Lectura y notas, jueves por la tarde", "propuesto",
     "90 minutos: unas pocas entradas de la lista, elegidas por una pregunta del esquema en curso; notas en notas/.",
     "La lectura tiene su propio tiempo y deja de invadir la redacción."),
    ("blog", "semana", "Blog sábado", "Entrada del blog, sábado por la mañana", "prueba",
     "Una entrada redactada de una vez, publicada la semana siguiente tras una relectura.",
     "Práctica de ser leído por desconocidos, en pasos pequeños y regulares."),
    ("revision", "semana", "Revisión viernes", "Revisión semanal, viernes", "propuesto",
     "30 minutos: vaciar entrada.md, mirar los recuentos de las listas de lectura, revisar las piezas, fijar la primera sesión de la semana siguiente.",
     "Evita que las bandejas se conviertan en otra cosa en la que vas atrasado."),
    ("listas", "semana", "Listas de lectura", "Listas de lectura con límites", "uso",
     "lecturas.md y bookReadingList.md, con prioridades, un recuento y un límite; nada se borra solo.",
     "Cada enlace guardado tiene un plan y deja de rondar; pone tope al acaparamiento."),
    ("ventana", "semana", "Ventana de noticias", "Noticias y Substacks en una sola ventana al día", "propuesto",
     "Una ventana fija después de escribir; los boletines, fuera de la bandeja de entrada.",
     "Nada de leer antes de redactar: la lectura a medias deja residuo de atención."),
    ("herramientas", "largo", "Hora de herramientas", "Una hora al mes para las herramientas, y nada más", "propuesto",
     "Las ideas sobre herramientas esperan en ideas-config.md hasta entonces.",
     "El sistema no debe sustituir a la escritura: se mide en sesiones, no en funciones nuevas."),
    ("retiro", "largo", "Días de retiro", "Dos o tres días de retiro cada trimestre", "propuesto",
     "Calendario bloqueado, solo o con colegas, para la fase que necesita tramos largos.",
     "Tiempo protegido y una comunidad de práctica: lo que se atribuye a los retiros."),
    ("lectorBorrador", "largo", "Lectura «Borrador:»", "Lecturas de borradores con Claude", "propuesto",
     "Pegar un pasaje con el encabezado Borrador: y recibir qué está vivo y el problema principal.",
     "No cuesta nada enseñarlo; protesta cuando la lectura sea demasiado amable."),
    ("colega", "largo", "Colega de confianza", "Un colega de confianza por artículo", "propuesto",
     "Un borrador temprano, antes de que parezca listo; apunta antes qué esperas que diga.",
     "La distancia entre lo esperado y lo dicho es la lección, y el miedo encoge."),
    ("grupo", "largo", "Grupo de escritura", "Un grupo de escritura", "propuesto",
     "Dos o tres personas, una hora de escritura en silencio entre cinco minutos de decir qué harás y qué hiciste.",
     "La versión más barata de lo que ofrecen los retiros."),
]
FALLOS = [
    ("sistema", "El sistema sustituyó a la escritura", "un rato de redactar gastado en configurar"),
    ("critico", "Llegó el crítico mientras redactaba", "reescribir el mismo párrafo"),
    ("leer", "La lectura sustituyó a la escritura", "«no puedo escribir esto hasta haber leído…»"),
    ("abrir", "Abrir sustituyó a leer", "pestañas y enlaces guardados acumulándose"),
    ("piezas", "Demasiadas piezas a la vez", "tres borradores abiertos, ninguno avanza"),
    ("institucion", "La institución se quedó con las mañanas", "ratos de redactar perdidos"),
    ("verguenza", "Un tropiezo se volvió vergüenza", "evitar el checkin"),
]
SEMANA = [
    ("lun", "Redactar, lunes", "borrador3"),
    ("mie", "Redactar, miércoles", "borrador3"),
    ("vie", "Redactar, viernes", "borrador3"),
    ("corto1", "Rato corto", "cortos"),
    ("corto2", "Segundo rato corto", "cortos"),
    ("jue", "Lectura y notas", "lectura"),
    ("blog", "Entrada del blog", "blog"),
    ("rev", "Revisión semanal", "revision"),
    ("sig", "Todas las sesiones acabaron con una línea Siguiente", "siguiente"),
]


# ---- Ficheros ---------------------------------------------------------------
def leer(p):
    try:
        return p.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None


def escribir(p, lineas):
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".bucle-")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lineas).rstrip("\n") + "\n")
    os.replace(tmp, p)


def bucle_inicial():
    out = ["# El bucle de escritura", "",
           "<!-- Una línea por elemento. estado: uso, prueba, propuesto o fuera. Tras → va tu nota.",
           "     Puedes editarlo a mano; bucle.py lo lee y lo escribe. -->", ""]
    for aid, titulo in ANILLOS:
        out.append("## " + titulo)
        out.append("")
        for c in CATALOGO:
            if c[1] == aid:
                out.append(f"- {c[3]} · id:{c[0]} estado:{c[4]}")
        out.append("")
    return out


def anillo_de(titulo):
    t = titulo.lower()
    if "sesi" in t:
        return "sesion"
    if "seman" in t:
        return "semana"
    return "largo"


LINEA = re.compile(r"^\s*[-*]\s+(.+)$")


def partir(cuerpo):
    """'Nombre · id:x estado:y → nota' -> (nombre, campos, nota)."""
    nota = ""
    if " → " in cuerpo:
        cuerpo, nota = cuerpo.split(" → ", 1)
    if " · " in cuerpo:
        nombre, campos = cuerpo.rsplit(" · ", 1)
    else:
        nombre, campos = cuerpo, ""
    return nombre.strip(), campos.strip(), nota.strip()


def leer_bucle():
    lineas = leer(BUCLE)
    if lineas is None:
        lineas = bucle_inicial()
        escribir(BUCLE, lineas)
    cat = {c[0]: c for c in CATALOGO}
    elementos, anillo = [], "sesion"
    for l in lineas:
        if l.startswith("## "):
            anillo = anillo_de(l[3:])
            continue
        m = LINEA.match(l)
        if not m:
            continue
        nombre, campos, nota = partir(m.group(1))
        f = dict(re.findall(r"(\w+):(\S+)", campos))
        eid = f.get("id") or re.sub(r"\W+", "-", nombre.lower()).strip("-")[:30]
        estado = f.get("estado", "propuesto")
        if estado not in ESTADOS:
            estado = "propuesto"
        c = cat.get(eid)
        elementos.append({
            "id": eid, "anillo": anillo, "nombre": nombre, "estado": estado, "nota": nota,
            "corto": c[2] if c else (nombre if len(nombre) <= 22 else nombre[:21] + "…"),
            "que": c[5] if c else "", "porque": c[6] if c else "",
        })
    return elementos


def guardar_elemento(eid, estado=None, nota=None):
    lineas = leer(BUCLE) or bucle_inicial()
    for i, l in enumerate(lineas):
        m = LINEA.match(l)
        if not m:
            continue
        nombre, campos, viejo = partir(m.group(1))
        f = dict(re.findall(r"(\w+):(\S+)", campos))
        if f.get("id") != eid:
            continue
        if estado in ESTADOS:
            if re.search(r"\bestado:\S+", campos):
                campos = re.sub(r"\bestado:\S+", "estado:" + estado, campos)
            else:
                campos = (campos + " estado:" + estado).strip()
        n = viejo if nota is None else " / ".join(x.strip() for x in nota.splitlines() if x.strip())
        lineas[i] = f"- {nombre} · {campos}" + (f" → {n}" if n else "")
        escribir(BUCLE, lineas)
        return True
    return False


SEM_TIT = re.compile(r"^## (\d{4}-W\d{2})\s*$")


def leer_semanas():
    lineas = leer(SEMANAL) or []
    semanas, actual = {}, None
    for l in lineas:
        m = SEM_TIT.match(l)
        if m:
            actual = semanas.setdefault(m.group(1), {"checks": {}, "fallos": [], "nota": []})
            continue
        if l.startswith("## "):
            actual = None
            continue
        if actual is None:
            continue
        m = re.match(r"^\s*[-*]\s+\[([ xX])\]\s+.*·\s*(\w+)\s*$", l)
        if m:
            # si dos equipos dejaron la misma línea marcada y sin marcar, gana la marcada
            actual["checks"][m.group(2)] = actual["checks"].get(m.group(2), False) or m.group(1) != " "
        elif l.lower().startswith("fallos:"):
            for x in re.split(r"[,\s]+", l.split(":", 1)[1]):
                if x and x not in actual["fallos"]:
                    actual["fallos"].append(x)
        elif l.startswith("→ "):
            if l[2:] not in actual["nota"]:
                actual["nota"].append(l[2:])
    for s in semanas.values():
        s["nota"] = "\n".join(s["nota"])
    return semanas


def guardar_semana(sid, checks, fallos, nota):
    if not re.fullmatch(r"\d{4}-W\d{2}", sid or ""):
        return False
    lineas = leer(SEMANAL) or ["# Revisión semanal", "",
                               "<!-- Una sección por semana, la más reciente arriba. bucle.py la lee y la escribe. -->", ""]
    nuevo = ["## " + sid]
    for wid, texto, _ in SEMANA:
        nuevo.append(f"- [{'x' if checks.get(wid) else ' '}] {texto} · {wid}")
    validos = [f[0] for f in FALLOS]
    fs = [f for f in fallos if f in validos]
    if fs:
        nuevo.append("Fallos: " + ", ".join(fs))
    for x in (nota or "").splitlines():
        if x.strip():
            nuevo.append("→ " + x.strip())
    nuevo.append("")
    # quitar la sección vieja de esa semana
    ini = next((i for i, l in enumerate(lineas) if l.strip() == "## " + sid), None)
    if ini is not None:
        fin = next((j for j in range(ini + 1, len(lineas)) if lineas[j].startswith("## ")), len(lineas))
        del lineas[ini:fin]
    # meterla en orden, la más reciente arriba
    pos = next((i for i, l in enumerate(lineas) if SEM_TIT.match(l) and SEM_TIT.match(l).group(1) < sid), None)
    if pos is None:
        while lineas and not lineas[-1].strip():
            lineas.pop()
        lineas += [""] + nuevo
    else:
        lineas[pos:pos] = nuevo
    escribir(SEMANAL, lineas)
    return True


def dias_checkin():
    """Días con «sí» en el registro de checkin, contados por semana ISO."""
    cuenta = {}
    for l in leer(CHECKIN) or []:
        m = re.match(r"^## (\d{4}-\d{2}-\d{2})\b.*·\s*s[ií]\s*·", l)
        if m:
            y, w, _ = dt.date.fromisoformat(m.group(1)).isocalendar()
            k = f"{y}-W{w:02d}"
            cuenta[k] = cuenta.get(k, 0) + 1
    return cuenta


def datos():
    return {
        "anillos": [{"id": a, "nombre": n} for a, n in ANILLOS],
        "elementos": leer_bucle(),
        "semanas": leer_semanas(),
        "items": [{"id": i, "t": t, "c": c} for i, t, c in SEMANA],
        "fallos": [{"id": i, "t": t, "s": s} for i, t, s in FALLOS],
        "checkin": dias_checkin(),
        "ficheros": [str(BUCLE.relative_to(REPO)), str(SEMANAL.relative_to(REPO))],
    }


# ---- Servidor ---------------------------------------------------------------
class Manejador(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def enviar(self, cuerpo, tipo="application/json; charset=utf-8", codigo=200):
        b = cuerpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.enviar(PAGINA, "text/html; charset=utf-8")
        elif self.path == "/api/datos":
            self.enviar(json.dumps(datos(), ensure_ascii=False))
        else:
            self.enviar('{"error":"no existe"}', codigo=404)

    def do_POST(self):
        # solo desde esta misma página: evita que otra web escriba en tus ficheros
        origen = self.headers.get("Origin")
        if origen and not re.match(r"^http://(localhost|127\.0\.0\.1):\d+$", origen):
            return self.enviar('{"error":"origen no permitido"}', codigo=403)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            p = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self.enviar('{"error":"petición mal formada"}', codigo=400)
        if self.path == "/api/elemento":
            ok = guardar_elemento(str(p.get("id", "")), p.get("estado"), p.get("nota"))
        elif self.path == "/api/semana":
            ok = guardar_semana(str(p.get("semana", "")), p.get("checks") or {}, p.get("fallos") or [], p.get("nota", ""))
        else:
            return self.enviar('{"error":"no existe"}', codigo=404)
        if not ok:
            return self.enviar('{"error":"no encontrado"}', codigo=404)
        self.enviar(json.dumps(datos(), ensure_ascii=False))


def puerto_libre(desde):
    for p in range(desde, desde + 20):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    sys.exit("No encuentro un puerto libre entre %d y %d." % (desde, desde + 19))


def abrir(url):
    if shutil.which("termux-open-url"):
        subprocess.Popen(["termux-open-url", url])
    else:
        webbrowser.open(url)


def main():
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        return
    puerto = PUERTO
    if "--puerto" in args:
        try:
            puerto = int(args[args.index("--puerto") + 1])
        except (IndexError, ValueError):
            sys.exit("Uso: --puerto 8800")
    if not NOTAS.is_dir():
        sys.exit(f"No encuentro {NOTAS}. bucle.py tiene que estar en academic-writing/herramientas/.")
    leer_bucle()  # crea notas/bucle.md la primera vez
    puerto = puerto_libre(puerto)
    url = f"http://localhost:{puerto}/"
    srv = http.server.HTTPServer(("127.0.0.1", puerto), Manejador)
    print(f"El bucle está en {url}")
    print(f"Guarda en {BUCLE.relative_to(REPO)} y {SEMANAL.relative_to(REPO)}.")
    print("Ctrl-C para cerrar; después, aldia.")
    if "--no-abrir" not in args:
        threading.Timer(0.6, abrir, [url]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nCerrado. Recuerda: aldia")


PAGINA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>El bucle de escritura</title>
<style>
:root{color-scheme:light dark;--sea:light-dark(#bfe3ee,#123545);--land:light-dark(#fbfbf2,#0d1c24);--ink:light-dark(#13242e,#e6eef0);--soft:light-dark(#5b6b73,#9fb3bb);--brown:light-dark(#a8551b,#d9894f);--route:light-dark(#d6127e,#ff4fa8);--line:light-dark(#d9dccf,#24404c)}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--land);color:var(--ink);font:16px/1.55 Overpass,"Segoe UI",system-ui,sans-serif;overflow-x:clip}
h1,h2,h3{font-weight:800;line-height:1.05;margin:0}
button,select,textarea,input{font:inherit;color:inherit}
.wrap{max-width:1240px;margin:0 auto;padding:0 20px}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
header{background:var(--sea);padding:28px 0 0}
header h1{font-size:clamp(32px,5vw,52px)}
header p{max-width:62ch;margin:8px 0 0}
.mapa{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:24px;align-items:start;padding:18px 0 28px}
@media(max-width:860px){.mapa{grid-template-columns:minmax(0,1fr)}}
svg#rueda{width:100%;height:auto;display:block}
#rueda .anillo{fill:none;stroke:var(--brown);stroke-width:1.2;stroke-dasharray:3 5;opacity:.7}
#rueda .ruta{fill:none;stroke:var(--route);stroke-width:2.5;opacity:.35}
#rueda .nodo{cursor:pointer}
#rueda .nodo circle{stroke-width:3}
#rueda .nodo text{font:600 12.5px Overpass,"Segoe UI",sans-serif;fill:var(--ink);paint-order:stroke;stroke:var(--sea);stroke-width:4px}
#rueda .nodo:focus{outline:none}
#rueda .nodo:focus circle,#rueda .nodo.sel circle{stroke:var(--ink);stroke-width:4}
#rueda .rot{font:800 12px Overpass,"Segoe UI",sans-serif;fill:var(--brown)}
#rueda .centro{font:800 15px Overpass,"Segoe UI",sans-serif;fill:var(--ink)}
.ficha{background:var(--land);border:2px solid var(--ink);border-radius:6px;padding:18px}
.ficha h2{font-size:26px;margin-bottom:4px}
.ficha .donde{color:var(--soft);font-size:14px}
.ficha p{margin:10px 0}
.estados{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
.estados button{min-height:44px;padding:0 14px;border-radius:22px;border:2px solid var(--ink);background:transparent;cursor:pointer}
.estados button[aria-pressed=true]{background:var(--ink);color:var(--land)}
textarea{width:100%;min-height:84px;padding:10px;border:1.5px solid var(--line);border-radius:6px;background:var(--land);font-size:16px}
textarea:focus,button:focus-visible,input:focus-visible{outline:3px solid var(--route);outline-offset:2px}
.leyenda{display:flex;flex-wrap:wrap;gap:16px;font-size:14px;margin-top:10px}
.leyenda span{display:inline-flex;align-items:center;gap:6px}
.pt{width:14px;height:14px;border-radius:50%;display:inline-block;border:3px solid;flex:none}
.guardado{font-size:13px;color:var(--soft);min-height:1.4em}
section{padding:36px 0;border-top:1px solid var(--line)}
section h2{font-size:clamp(26px,3.4vw,36px)}
.sub{color:var(--soft);margin:6px 0 18px;max-width:70ch}
.semana{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px}
@media(max-width:860px){.semana{grid-template-columns:minmax(0,1fr)}}
.nav{display:flex;align-items:center;gap:10px;margin-bottom:14px;flex-wrap:wrap}
.nav button{min-height:44px;min-width:44px;border:2px solid var(--ink);background:transparent;border-radius:6px;cursor:pointer;padding:0 12px}
.nav strong{font-size:20px}
.check{display:flex;align-items:center;gap:12px;min-height:44px;padding:4px 0;border-bottom:1px solid var(--line);cursor:pointer}
.check input{width:22px;height:22px;accent-color:var(--route);flex:none}
.check small{color:var(--soft);margin-left:auto;text-align:right}
.cuenta{font-size:44px;font-weight:800;line-height:1;color:var(--route)}
.hist{display:grid;gap:6px;margin-top:12px}
.hist div{display:grid;grid-template-columns:8em minmax(0,1fr) 3em;gap:10px;align-items:center;font-size:14px}
.barra{height:14px;background:var(--line);border-radius:7px;overflow:hidden}
.barra i{display:block;height:100%;background:var(--route)}
h3{font-size:19px;margin:22px 0 6px}
.anillos{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px}
@media(max-width:860px){.anillos{grid-template-columns:minmax(0,1fr)}}
.anillos ul{list-style:none;margin:0;padding:0}
.anillos li{border-bottom:1px solid var(--line)}
.anillos li button{all:unset;box-sizing:border-box;display:flex;gap:10px;align-items:center;width:100%;min-height:44px;cursor:pointer;padding:6px 0}
.anillos li button:focus-visible{outline:3px solid var(--route)}
.anillos .est{margin-left:auto;font-size:13px;color:var(--soft);white-space:nowrap}
.anillos .drop{text-decoration:line-through;color:var(--soft)}
.anillos .nota-mini{font-size:13px;color:var(--soft);padding:0 0 8px 24px}
footer{padding:24px 0 40px;color:var(--soft);font-size:14px}
.error{background:var(--route);color:#fff;padding:10px 20px;display:none}
</style>
</head>
<body>
<div class="error" id="error"></div>
<header>
  <div class="wrap">
    <h1>El bucle de escritura</h1>
    <p>Tres anillos, de dentro afuera: lo que ocurre en cada sesión de redacción, cada semana, y cada mes o trimestre. Toca cualquier punto para ver qué es y por qué está ahí, marca si de verdad forma parte de tu rutina y apunta qué cambiarías.</p>
    <div class="mapa">
      <svg id="rueda" viewBox="0 0 640 640" role="group" aria-label="El bucle de escritura, en tres anillos"></svg>
      <div>
        <div class="ficha" id="ficha" aria-live="polite">Cargando…</div>
        <div class="leyenda" id="leyenda"></div>
      </div>
    </div>
  </div>
</header>

<section>
  <div class="wrap">
    <h2>Esta semana, comprobada</h2>
    <p class="sub">Marca lo que de verdad ocurrió. Es un recuento, no un veredicto: un rato perdido se responde con el siguiente a su duración normal, nunca doblando. Desaparecen las casillas de lo que hayas marcado como fuera.</p>
    <div class="semana">
      <div>
        <div class="nav">
          <button id="antes" aria-label="Semana anterior">←</button>
          <strong id="sem-titulo"></strong>
          <button id="despues" aria-label="Semana siguiente">→</button>
          <button id="hoy">Esta semana</button>
        </div>
        <div id="checks"></div>
        <h3>¿Qué fallo apareció?</h3>
        <div id="fallos"></div>
      </div>
      <div>
        <div class="cuenta" id="cuenta"></div>
        <div id="cuenta-txt" class="sub"></div>
        <h3>Qué se interpuso, qué cambiar</h3>
        <textarea id="sem-nota" aria-label="Notas de la semana"></textarea>
        <div class="guardado" id="sem-guardado"></div>
        <h3>Las últimas ocho semanas</h3>
        <div class="hist" id="hist"></div>
      </div>
    </div>
  </div>
</section>

<section>
  <div class="wrap">
    <h2>Revisar la rutina</h2>
    <p class="sub">Cada elemento por anillo, con su estado y tu nota. Casi todo empezó como propuesta en nuestras conversaciones: solo tú decides qué está en uso. Toca una línea para abrirla arriba.</p>
    <div class="anillos" id="anillos"></div>
  </div>
</section>
<footer><div class="wrap" id="pie"></div></footer>

<script>
{
const EST = {
  uso: { t: "En uso", c: "var(--route)", fill: "var(--route)" },
  prueba: { t: "Probando", c: "var(--brown)", fill: "var(--land)" },
  propuesto: { t: "Propuesto", c: "var(--soft)", fill: "var(--land)" },
  fuera: { t: "Fuera", c: "var(--line)", fill: "var(--line)" },
};
const RADIOS = { sesion: 118, semana: 205, largo: 285 };
let D = null, sel = null, semana = isoWeek(new Date());
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const el = id => D.elementos.find(e => e.id === id);
const estado = id => (el(id) || {}).estado || "propuesto";

function isoWeek(d) {
  const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  t.setUTCDate(t.getUTCDate() + 4 - (t.getUTCDay() || 7));
  const y = t.getUTCFullYear();
  return y + "-W" + String(Math.ceil(((t - Date.UTC(y, 0, 1)) / 864e5 + 1) / 7)).padStart(2, "0");
}
function lunes(id) {
  const [y, w] = id.split("-W").map(Number), j = new Date(Date.UTC(y, 0, 4));
  j.setUTCDate(j.getUTCDate() - ((j.getUTCDay() || 7) - 1) + (w - 1) * 7);
  return j;
}
function shiftWeek(id, n) {
  const m = lunes(id); m.setUTCDate(m.getUTCDate() + n * 7);
  return isoWeek(new Date(m.getUTCFullYear(), m.getUTCMonth(), m.getUTCDate()));
}
function weekLabel(id) {
  const m = lunes(id), s = new Date(m); s.setUTCDate(m.getUTCDate() + 6);
  const f = d => d.toLocaleDateString("es-ES", { day: "numeric", month: "short", timeZone: "UTC" });
  return f(m) + " – " + f(s);
}

async function api(ruta, cuerpo) {
  const r = await fetch(ruta, cuerpo ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) } : {});
  if (!r.ok) throw new Error("el servidor respondió " + r.status);
  return r.json();
}
function fallo(e) {
  $("error").style.display = "block";
  $("error").textContent = "No se pudo guardar ni leer (" + e.message + "). ¿Sigue abierto bucle.py en la terminal?";
}

/* ---------- mapa ---------- */
function drawMap() {
  const cx = 320, cy = 320;
  let h = '<defs><marker id="flecha" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10z" fill="var(--route)" opacity=".6"/></marker></defs>';
  h += `<circle cx="${cx}" cy="${cy}" r="300" fill="var(--sea)" opacity=".35"/>`;
  for (const A of D.anillos) {
    const r = RADIOS[A.id];
    h += `<circle class="anillo" cx="${cx}" cy="${cy}" r="${r}"/>`;
    h += `<path class="ruta" marker-end="url(#flecha)" d="M ${cx} ${cy - r} A ${r} ${r} 0 0 1 ${cx + r * Math.sin(1.2)} ${cy - r * Math.cos(1.2)}"/>`;
    h += `<text class="rot" x="${cx}" y="${cy - r - 10}" text-anchor="middle">${esc(A.nombre)}</text>`;
  }
  h += `<text class="centro" x="${cx}" y="${cy - 4}" text-anchor="middle">la siguiente</text><text class="centro" x="${cx}" y="${cy + 14}" text-anchor="middle">frase</text>`;
  for (const A of D.anillos) {
    const r = RADIOS[A.id], items = D.elementos.filter(e => e.anillo === A.id);
    items.forEach((c, i) => {
      const a = (i + 0.5) / items.length * 2 * Math.PI, x = cx + r * Math.sin(a), y = cy - r * Math.cos(a);
      const e = EST[c.estado], der = Math.sin(a) >= 0;
      h += `<g class="nodo${c.id === sel ? " sel" : ""}" tabindex="0" role="button" data-id="${esc(c.id)}" aria-label="${esc(c.nombre)}, ${e.t}">
        <circle cx="${x}" cy="${y}" r="9" fill="${e.fill}" stroke="${e.c}"/>
        <text x="${x + (der ? 14 : -14)}" y="${y + 4}" text-anchor="${der ? "start" : "end"}"${c.estado === "fuera" ? ' text-decoration="line-through" opacity=".55"' : ""}>${esc(c.corto)}</text></g>`;
    });
  }
  $("rueda").innerHTML = h;
}
$("rueda").addEventListener("click", e => { const g = e.target.closest(".nodo"); if (g) pick(g.dataset.id); });
$("rueda").addEventListener("keydown", e => { const g = e.target.closest(".nodo"); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); pick(g.dataset.id); } });
$("leyenda").innerHTML = Object.values(EST).map(e => `<span><i class="pt" style="border-color:${e.c};background:${e.fill}"></i>${e.t}</span>`).join("");

function pick(id) { sel = id; drawMap(); drawFicha(); }

function drawFicha() {
  const c = el(sel);
  if (!c) { $("ficha").textContent = ""; return; }
  const anillo = D.anillos.find(a => a.id === c.anillo).nombre;
  $("ficha").innerHTML = `<div class="donde">${esc(anillo)}</div><h2>${esc(c.nombre)}</h2>
    ${c.que ? `<p>${esc(c.que)}</p>` : ""}${c.porque ? `<p><strong>Por qué:</strong> ${esc(c.porque)}</p>` : ""}
    <div class="estados" role="group" aria-label="Estado">${Object.entries(EST).map(([k, v]) => `<button data-e="${k}" aria-pressed="${k === c.estado}">${v.t}</button>`).join("")}</div>
    <label for="c-nota"><strong>Tu nota</strong> (qué cambiar, qué has notado)</label>
    <textarea id="c-nota"></textarea><div class="guardado" id="c-guardado"></div>`;
  $("c-nota").value = c.nota;
  $("ficha").querySelectorAll(".estados button").forEach(b => b.addEventListener("click", () => guardarEl({ id: c.id, estado: b.dataset.e })));
  let t;
  $("c-nota").addEventListener("input", ev => {
    clearTimeout(t); $("c-guardado").textContent = "…";
    t = setTimeout(() => guardarEl({ id: c.id, nota: ev.target.value }, true), 800);
  });
}
async function guardarEl(p, esNota) {
  try {
    D = await api("/api/elemento", p);
    if (esNota) { drawList(); $("c-guardado").textContent = "Guardado en notas/bucle.md"; }
    else renderAll();
  } catch (e) { fallo(e); }
}

/* ---------- semana ---------- */
function wk() { return D.semanas[semana] || { checks: {}, fallos: [], nota: "" }; }
function activos() { return D.items.filter(w => estado(w.c) !== "fuera"); }
function drawWeek() {
  const d = wk(), items = activos(), ck = D.checkin[semana] || 0;
  $("sem-titulo").textContent = weekLabel(semana) + (semana === isoWeek(new Date()) ? " (esta)" : "");
  $("checks").innerHTML = items.map(w => `<label class="check"><input type="checkbox" data-w="${esc(w.id)}" ${d.checks[w.id] ? "checked" : ""}>${esc(w.t)}<small>${esc(EST[estado(w.c)].t)}</small></label>`).join("");
  $("fallos").innerHTML = D.fallos.map(g => `<label class="check"><input type="checkbox" data-g="${esc(g.id)}" ${d.fallos.includes(g.id) ? "checked" : ""}>${esc(g.t)}<small>${esc(g.s)}</small></label>`).join("");
  const n = items.filter(w => d.checks[w.id]).length;
  $("cuenta").textContent = n + " de " + items.length;
  $("cuenta-txt").textContent = "cumplidos esta semana · checkin registra " + ck + (ck === 1 ? " día escrito" : " días escritos");
  const ta = $("sem-nota"); if (document.activeElement !== ta) ta.value = d.nota || "";
  drawHist();
}
function drawHist() {
  const items = activos(); let filas = "", id = isoWeek(new Date());
  for (let i = 0; i < 8; i++) {
    const d = D.semanas[id], n = d ? items.filter(w => d.checks[w.id]).length : 0;
    const pct = items.length ? Math.round(n / items.length * 100) : 0;
    filas += `<div><span>${esc(weekLabel(id))}</span><span class="barra"><i style="width:${pct}%"></i></span><span>${n}/${items.length}</span></div>`;
    id = shiftWeek(id, -1);
  }
  $("hist").innerHTML = filas;
}
function semanaActual() {
  const d = wk();
  return { semana, checks: { ...d.checks }, fallos: [...d.fallos], nota: $("sem-nota").value };
}
async function guardarSem(p, esNota) {
  try {
    D = await api("/api/semana", p);
    if (esNota) { drawHist(); $("sem-guardado").textContent = "Guardado en notas/revision-semanal.md"; }
    else drawWeek();
  } catch (e) { fallo(e); }
}
$("checks").addEventListener("change", e => { const id = e.target.dataset.w; if (!id) return; const p = semanaActual(); p.checks[id] = e.target.checked; guardarSem(p); });
$("fallos").addEventListener("change", e => {
  const id = e.target.dataset.g; if (!id) return; const p = semanaActual();
  p.fallos = e.target.checked ? [...new Set([...p.fallos, id])] : p.fallos.filter(x => x !== id); guardarSem(p);
});
let tn; $("sem-nota").addEventListener("input", () => { clearTimeout(tn); $("sem-guardado").textContent = "…"; tn = setTimeout(() => guardarSem(semanaActual(), true), 800); });
$("antes").addEventListener("click", () => { semana = shiftWeek(semana, -1); drawWeek(); });
$("despues").addEventListener("click", () => { semana = shiftWeek(semana, 1); drawWeek(); });
$("hoy").addEventListener("click", () => { semana = isoWeek(new Date()); drawWeek(); });

/* ---------- lista ---------- */
function drawList() {
  $("anillos").innerHTML = D.anillos.map(A => `<div><h3>${esc(A.nombre)}</h3><ul>${D.elementos.filter(c => c.anillo === A.id).map(c => {
    const e = EST[c.estado];
    return `<li><button data-id="${esc(c.id)}"><i class="pt" style="border-color:${e.c};background:${e.fill}"></i><span class="${c.estado === "fuera" ? "drop" : ""}">${esc(c.nombre)}</span><span class="est">${e.t}</span></button>${c.nota ? `<div class="nota-mini">${esc(c.nota.length > 120 ? c.nota.slice(0, 120) + "…" : c.nota)}</div>` : ""}</li>`;
  }).join("")}</ul></div>`).join("");
}
$("anillos").addEventListener("click", e => { const b = e.target.closest("button[data-id]"); if (b) { pick(b.dataset.id); $("rueda").scrollIntoView({ behavior: "smooth", block: "start" }); } });

function renderAll() {
  if (!sel || !el(sel)) sel = D.elementos.length ? D.elementos[0].id : null;
  drawMap(); drawFicha(); drawWeek(); drawList();
  $("pie").textContent = "Se guarda en " + D.ficheros.join(" y ") + ". Al terminar, cierra bucle.py con Ctrl-C y ejecuta aldia.";
}
async function cargar() {
  try { D = await api("/api/datos"); $("error").style.display = "none"; renderAll(); } catch (e) { fallo(e); }
}
// si editas los ficheros a mano mientras tanto, la página se pone al día al volver a ella
addEventListener("focus", () => { const a = document.activeElement; if (!a || a.tagName !== "TEXTAREA") cargar(); });
cargar();
}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
