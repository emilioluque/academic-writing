#!/usr/bin/env python3
"""checkin: el check-in diario de escritura. Solo necesita Python 3.8+ y git.

  checkin              hacer el check-in ahora
  checkin --resumen    ver las dos últimas semanas sin responder nada
  checkin --si-toca    solo si es día y hora de aviso y aún no está hecho
                       (lo llama tu perfil de PowerShell o tu .bashrc/.zshrc)
  checkin --ventana    igual, pero espera Enter al final (Programador de tareas)
  checkin --instalar   dejarlo preparado en este equipo (una vez por equipo)

Pon este archivo en la raíz de tu repositorio de escritura o en una carpeta
herramientas/ dentro de él. Escribe en la raíz del repositorio:
  registro-checkin.md  una entrada por día: sí/no, minutos, pieza, plan
  evitacion.md         la línea de evitación, solo si decides apuntarla
y lee registro-sesiones.md, el que llena :Borrador en Neovim.

Sin rachas a propósito: una racha que vuelve a cero castiga el día perdido.
La medida es la del plan: días de aviso con escritura, de cada diez.
"""

# ---- Ajustes ------------------------------------------------------------
HORA = "19:35"            # desde qué hora pregunta
DIAS = {1, 2, 3, 4, 5}    # días de aviso: 1 = lunes ... 7 = domingo
SUBIR = True              # commit y push del registro al terminar
TRAER = True              # git pull antes de preguntar (¿ya lo hiciste en otro equipo?)
# -------------------------------------------------------------------------

import datetime as dt
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS = os.name == "nt"
SCRIPT = Path(__file__).resolve()
AQUI = SCRIPT.parent
REPO = AQUI.parent if AQUI.name == "herramientas" else AQUI
CHECKIN = REPO / "registro-checkin.md"
EVITACION = REPO / "evitacion.md"
# Dónde busca el registro de :Borrador, en este orden
SESIONES_POSIBLES = [
    REPO / "registro-sesiones.md",
    Path.home() / "escritura" / "escritura-academica" / "registro-sesiones.md",
]
if WINDOWS:
    CACHE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "checkin"
else:
    CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "checkin"

NOMBRES = ["", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
LETRAS = ["", "L", "M", "X", "J", "V", "S", "D"]
MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

# ---- Colores ----------------------------------------------------------------
try:
    import readline  # noqa: F401 (edición de línea en las preguntas, fuera de Windows)
    _RL = True
except ImportError:
    _RL = False

_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
if WINDOWS and _COLOR:
    os.system("")  # activa los códigos ANSI en la consola de Windows


def _c(code, prompt=False):
    if not _COLOR:
        return ""
    s = f"\033[{code}m"
    return f"\001{s}\002" if (prompt and _RL) else s


B, T, V, R = _c(1), _c(2), _c(32), _c(0)
PB, PT, PR = _c(1, True), _c(2, True), _c(0, True)

HOY = dt.date.today()


# ---- Registro ---------------------------------------------------------------
RE_CAB = re.compile(r"^## (\d{4}-\d{2}-\d{2}) \S+ · (sí|no)(.*)$")
RE_MIN = re.compile(r" · (\d+) min")
RE_SES = re.compile(r"^- (\d{4}-\d{2}-\d{2}) [\d:]+ · (.*) · (\d+) min · ([+-]?\d+) palabras")


def leer(path):
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def entradas():
    """{fecha: (estado, minutos, resto de la cabecera)}"""
    out = {}
    for linea in leer(CHECKIN):
        m = RE_CAB.match(linea)
        if m:
            mins = RE_MIN.search(m.group(3))
            out[m.group(1)] = (m.group(2), int(mins.group(1)) if mins else 0,
                               linea.split(" · ", 1)[1])
    return out


def sesiones_de_hoy():
    hoy = HOY.isoformat()
    n = mins = pal = 0
    pieza = ""
    for p in SESIONES_POSIBLES:
        if p.exists():
            for linea in leer(p):
                m = RE_SES.match(linea)
                if m and m.group(1) == hoy:
                    n += 1
                    mins += int(m.group(3))
                    pal += int(m.group(4))
                    pieza = re.split(r"[\\/]", m.group(2))[-1]
            break
    return n, mins, pal, pieza


def ultima_pieza():
    pieza = ""
    for linea in leer(CHECKIN):
        if RE_CAB.match(linea) and " · sí" in linea:
            campo = linea.rsplit(" · ", 1)[-1].strip()
            if not (campo.endswith("min") or campo.endswith("palabras") or campo == "sí"):
                pieza = campo
    return pieza


def ultimo_plan():
    plan = ""
    for linea in leer(CHECKIN):
        if linea.startswith("- Siguiente"):
            plan = linea[len("- Siguiente "):]
    return plan


def anadir(path, texto):
    previo = path.read_bytes() if path.exists() else b""
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        if previo and not previo.endswith(b"\n"):
            f.write("\n")
        f.write(texto)


def quitar_dia(fecha):
    fuera, dentro = [], False
    for linea in leer(CHECKIN):
        if linea.startswith(f"## {fecha} "):
            dentro = True
            continue
        if linea.startswith("## "):
            dentro = False
        if not dentro:
            fuera.append(linea)
    CHECKIN.write_text("\n".join(fuera) + "\n", encoding="utf-8", newline="\n")


# ---- Preguntas --------------------------------------------------------------
def pregunta(texto, defecto=""):
    p = texto + (f" {PT}[{defecto}]{PR}" if defecto else "") + ": "
    try:
        r = input(p).strip()
    except EOFError:
        r = ""
    return r or defecto


def si_no(texto, defecto="n"):
    op = "[S/n]" if defecto == "s" else "[s/N]"
    r = pregunta(f"{texto} {op}") or defecto
    return r.lower() in ("s", "si", "sí", "y", "yes")


# ---- Git --------------------------------------------------------------------
def git(*args, timeout=None):
    try:
        return subprocess.run(["git", "-C", str(REPO), *args], timeout=timeout,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def es_repo():
    return git("rev-parse")


def traer():
    if not (TRAER and es_repo()):
        return
    print(f"{T}Trayendo el registro de otros equipos...{R}", end="", flush=True)
    git("pull", "-q", "--rebase", "--autostash", timeout=30)
    print("\r\033[K" if _COLOR else "")


def asegurar_atributos():
    # Los registros solo crecen por el final: si dos equipos añaden a la vez,
    # git junta las dos versiones en lugar de declarar un conflicto.
    f = REPO / ".gitattributes"
    actuales = set(leer(f))
    for l in ("registro-checkin.md merge=union", "registro-sesiones.md merge=union",
              "evitacion.md merge=union"):
        if l not in actuales:
            anadir(f, l + "\n")


def subir():
    if not (SUBIR and es_repo()):
        return
    asegurar_atributos()
    archivos = ["registro-checkin.md", ".gitattributes"]
    if EVITACION.exists():
        archivos.append("evitacion.md")
    git("add", "--", *archivos)
    if not git("commit", "-q", "-m", f"check-in {HOY.isoformat()}", "--", *archivos):
        return
    print(f"{T}Subiendo el registro...{R} ", end="", flush=True)
    if git("pull", "-q", "--rebase", "--autostash", timeout=60) and git("push", "-q", timeout=60):
        print("hecho.")
    else:
        print("no he podido; se subirá con tu próximo guarda.")


# ---- Resumen ----------------------------------------------------------------
def resumen():
    e = entradas()
    l1 = l2 = ""
    hechos = posibles = 0
    for i in range(13, -1, -1):
        d = HOY - dt.timedelta(days=i)
        u = d.isoweekday()
        est = e.get(d.isoformat(), ("",))[0]
        l1 += LETRAS[u] + " "
        if est == "sí":
            l2 += f"{V}■{R} "
        elif est == "no":
            l2 += "□ "
        elif u in DIAS and i > 0:
            l2 += f"{T}·{R} "
        else:
            l2 += "  "
        if u in DIAS and (i > 0 or est):
            posibles += 1
            hechos += est == "sí"
    lunes = HOY - dt.timedelta(days=HOY.isoweekday() - 1)
    semana = sum(e.get((lunes + dt.timedelta(days=k)).isoformat(), ("", 0))[1]
                 for k in range(HOY.isoweekday()))
    print()
    print(f"{B}Últimas dos semanas{R}")
    print("  " + l1)
    print("  " + l2)
    print(f"  {T}■ escrito   □ no   · sin respuesta{R}")
    print(f"  Días de aviso con escritura: {B}{hechos} de {posibles}{R}"
          f" · esta semana: {B}{semana} min{R}")


# ---- El check-in ------------------------------------------------------------
def proxima_sesion():
    for i in range(1, 8):
        d = HOY + dt.timedelta(days=i)
        if d.isoweekday() in DIAS:
            nombre = NOMBRES[d.isoweekday()]
            return f"mañana, {nombre}" if i == 1 else f"el {nombre}"
    return "la próxima vez"


def checkin():
    CACHE.mkdir(parents=True, exist_ok=True)
    if not CHECKIN.exists():
        CHECKIN.write_text("# Check-in de escritura\n\n", encoding="utf-8", newline="\n")
    hoy = HOY.isoformat()
    print()
    print(f"{B}Check-in · {NOMBRES[HOY.isoweekday()]} {HOY.day} de {MESES[HOY.month]}{R}")

    ya = entradas().get(hoy)
    if ya:
        print(f"Ya hay check-in de hoy: {ya[2]}")
        if not si_no("¿Rehacerlo?", "n"):
            resumen()
            return
        quitar_dia(hoy)

    plan = ultimo_plan()
    if plan:
        print(f"{T}Te habías propuesto{R} {plan}")

    n, mins_s, pal_s, pieza_s = sesiones_de_hoy()
    if n:
        print(f"{T}:Borrador registró hoy{R} {n} {'sesión' if n == 1 else 'sesiones'}: "
              f"{mins_s} min, {pal_s:+d} palabras ({pieza_s}).")

    defecto = "s" if n else ""
    op = "[S/n, p = ahora no]" if n else "[s/n, p = ahora no]"
    print()
    r = pregunta(f"{PB}¿Has escrito hoy?{PR} {op}") or defecto
    r = r.lower()
    if r == "p":
        (CACHE / f"pospuesto-{hoy}").touch()
        print("Vale. Hoy no te lo vuelvo a preguntar en este equipo; escribe checkin cuando quieras.")
        return
    if r in ("s", "si", "sí", "y", "yes"):
        escrito = True
    elif r in ("n", "no"):
        escrito = False
    else:
        print("No he entendido la respuesta; vuelve a escribir checkin.")
        return

    cabecera = f"## {hoy} {NOMBRES[HOY.isoweekday()]}"
    cuerpo = ""
    if escrito:
        while True:
            mins = pregunta("¿Cuántos minutos, más o menos?", str(mins_s) if mins_s else "")
            if mins.isdigit():
                break
            print("  Un número, por favor (puede ser aproximado).")
        pal = pregunta(f"¿Palabras? {PT}(Enter salta){PR}", f"{pal_s:+d}" if n else "")
        pieza = pregunta("¿En qué pieza?", pieza_s or ultima_pieza())
        vivo = pregunta(f"En una línea, ¿qué está vivo en lo que has escrito? {PT}(Enter salta){PR}")
        cabecera += f" · sí · {int(mins)} min"
        if re.fullmatch(r"[+-]?\d+", pal):
            cabecera += f" · {int(pal):+d} palabras"
        if pieza:
            cabecera += f" · {pieza}"
        if vivo:
            cuerpo += f"- Vivo: {vivo}\n"
        print(f"{V}Anotado.{R} Lo que cuenta hoy es haberte sentado; la calidad se juzga otro día.")
    else:
        cabecera += " · no"
        print("Anotado. Un día sin escribir es un dato, no un veredicto. La próxima vez, la sesión")
        print("normal: no una más larga para compensar.")
        if si_no("¿Apuntas la evitación en evitacion.md?", "n"):
            hora = pregunta("  ¿A qué hora, más o menos?", dt.datetime.now().strftime("%H:%M"))
            tarea = pregunta("  ¿Qué tarea?", ultima_pieza())
            sent = pregunta("  ¿Qué sentiste, en una palabra?")
            pens = pregunta("  ¿Qué pensaste, en una frase?")
            lugar = pregunta("  ¿Qué hiciste en su lugar?")
            anadir(EVITACION, f'- {hoy} {hora} · {tarea} · {sent} · "{pens}" · {lugar}\n')
            print("  Apuntado. Sin análisis por ahora: solo recoges.")

    # Intención de implementación para la próxima sesión
    prox = proxima_sesion()
    print()
    print(f"{B}Próxima sesión ({prox}){R}")
    cuando = pregunta(f"  ¿Cuándo y dónde? {PT}(p. ej. 8:00, mesa del salón; Enter salta){PR}")
    paso = pregunta(f"  ¿Primer paso, de menos de cinco minutos? "
                    f"{PT}(p. ej. abrir cap2.md y escribir una frase mala){PR}")
    if cuando or paso:
        cuerpo += f"- Siguiente ({prox}): {cuando or '?'} → {paso or 'empezar'}\n"
        print(f"  {T}Plan:{R} {cuando or '?'} → {paso or 'empezar'}")

    anadir(CHECKIN, cabecera + "\n" + cuerpo + "\n")
    resumen()
    print()
    subir()


def toca():
    if HOY.isoweekday() not in DIAS:
        return False
    if dt.datetime.now().strftime("%H:%M") < HORA:
        return False
    if HOY.isoformat() in entradas():
        return False
    return not (CACHE / f"pospuesto-{HOY.isoformat()}").exists()


def limpiar_pospuestos():
    if CACHE.exists():
        for f in CACHE.glob("pospuesto-*"):
            if f.name != f"pospuesto-{HOY.isoformat()}":
                f.unlink(missing_ok=True)


# ---- Instalación ------------------------------------------------------------
MARCA_INI, MARCA_FIN = "# >>> checkin >>>", "# <<< checkin <<<"


def poner_bloque(archivo: Path, bloque: str):
    """Añade el bloque, o sustituye el que ya hubiera (también el de la versión en bash)."""
    try:
        texto = archivo.read_text(encoding="utf-8") if archivo.exists() else ""
    except UnicodeDecodeError:
        print(f"  {archivo}: no está en UTF-8 y no lo toco. Pega a mano estas líneas al final:")
        print("\n".join("    " + l for l in bloque.splitlines()))
        return
    nuevo = f"{MARCA_INI}\n{bloque}\n{MARCA_FIN}"
    if MARCA_INI in texto and MARCA_FIN in texto:
        a = texto.index(MARCA_INI)
        b = texto.index(MARCA_FIN) + len(MARCA_FIN)
        texto = texto[:a] + nuevo + texto[b:]
        accion = "actualizado"
    else:
        texto = texto + ("\n" if texto and not texto.endswith("\n") else "") + "\n" + nuevo + "\n"
        accion = "añadido"
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(texto, encoding="utf-8")
    print(f"  {archivo}: {accion}.")


def quitar_bloque(archivo: Path):
    if not archivo.exists():
        return
    try:
        texto = archivo.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return
    if MARCA_INI in texto and MARCA_FIN in texto:
        a = texto.index(MARCA_INI)
        b = texto.index(MARCA_FIN) + len(MARCA_FIN)
        archivo.write_text(texto[:a].rstrip("\n") + "\n" + texto[b:].lstrip("\n"), encoding="utf-8")
        print(f"  {archivo}: quitado el aviso de la versión en bash.")


def instalar():
    py = Path(sys.executable)
    if WINDOWS and py.name.lower() == "pythonw.exe":
        py = py.with_name("python.exe")
    print(f"{B}Preparando checkin en este equipo{R}")
    print(f"  Repositorio: {REPO}")
    print(f"  Python: {py}")
    if not es_repo():
        print(f"  {T}(Esta carpeta no es un repositorio git: el registro no se sincronizará.){R}")
    ses = next((p for p in SESIONES_POSIBLES if p.exists()), None)
    if ses is None:
        print(f"  {T}(Aún no hay registro-sesiones.md: para que :Borrador lo escriba aquí, en init.lua pon")
        print(f"   local REGISTRO = vim.fn.expand(\"{(REPO / 'registro-sesiones.md').as_posix()}\")){R}")
    elif ses.parent != REPO:
        print(f"  {T}(:Borrador escribe en {ses}, fuera del repositorio; conviene que init.lua apunte a")
        print(f"   {(REPO / 'registro-sesiones.md').as_posix()} para que viaje con git.){R}")
    asegurar_atributos()

    if WINDOWS:
        instalar_windows(py)
    else:
        cmd = f'"{py}" "{SCRIPT}"'
        bloque = f"alias checkin='{cmd}'\n{cmd} --si-toca"
        rcs = [Path.home() / ".bashrc"]
        if (Path.home() / ".zshrc").exists() or os.environ.get("SHELL", "").endswith("zsh"):
            rcs.append(Path.home() / ".zshrc")
        for rc in rcs:
            poner_bloque(rc, bloque)
    print()
    print(f"Listo. Abre un terminal nuevo y escribe {B}checkin{R} para probarlo.")


def instalar_windows(py: Path):
    # 1. La tarea programada: una ventana con el check-in a la hora de aviso
    dias = ",".join(f"'{d}'" for i, d in enumerate(
        ["", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
        if i in DIAS)
    ps = (
        "$ErrorActionPreference = 'Stop';"
        f"$a = New-ScheduledTaskAction -Execute '{py}' -Argument '\"{SCRIPT}\" --ventana'"
        f" -WorkingDirectory '{REPO}';"
        f"$t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek {dias} -At '{HORA}';"
        "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries"
        " -DontStopIfGoingOnBatteries;"
        "Register-ScheduledTask -TaskName 'Check-in escritura' -Action $a -Trigger $t"
        " -Settings $s -Force | Out-Null"
    )
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-Command", ps], capture_output=True, text=True)
    if r.returncode == 0:
        print(f"  Tarea «Check-in escritura» creada: a las {HORA} se abre una ventana con el check-in.")
    else:
        print("  No he podido crear la tarea programada:")
        print("  " + (r.stderr.strip().splitlines() or ["(sin mensaje)"])[0])

    # 2. La orden checkin y el aviso en PowerShell (5.1 y 7, si están)
    bloque = (
        f"function checkin {{ & '{py}' '{SCRIPT}' @args }}\n"
        f"if ((Get-Date -Format HHmm) -ge '{HORA.replace(':', '')}') "
        f"{{ & '{py}' '{SCRIPT}' --si-toca }}"
    )
    perfiles = set()
    for exe in ("powershell.exe", "pwsh.exe"):
        if exe == "pwsh.exe" and not shutil.which(exe):
            continue
        r = subprocess.run([exe, "-NoProfile", "-Command", "$PROFILE"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            perfiles.add(Path(r.stdout.strip()))
    for p in sorted(perfiles):
        poner_bloque(p, bloque)

    # 3. El aviso de la versión en bash ya no hace falta
    quitar_bloque(Path.home() / ".bashrc")


# ---- Entrada ----------------------------------------------------------------
def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    limpiar_pospuestos()
    if arg == "":
        checkin()
    elif arg == "--resumen":
        resumen()
        print()
    elif arg == "--instalar":
        instalar()
    elif arg == "--si-toca":
        if not (sys.stdin.isatty() and sys.stdout.isatty()) or not toca():
            return
        traer()
        if toca():
            checkin()
    elif arg == "--ventana":
        if not toca():
            return
        traer()
        if toca():
            checkin()
            print()
            try:
                input("Pulsa Enter para cerrar.")
            except EOFError:
                pass
    elif arg in ("-h", "--help"):
        print(__doc__)
    else:
        print(f"Opción desconocida: {arg}  (checkin --help)")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrumpido: el check-in de hoy no se ha guardado.")
