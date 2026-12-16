#!/usr/bin/env bash
# comprobar.sh: revisa que el sistema de escritura funciona en este equipo
# (Raspberry Pi, Chromebook, Linux, macOS, Termux). No cambia nada salvo una
# carpeta temporal que borra al terminar.
#   bash ~/escritura/academic-writing/herramientas/comprobar.sh

ESC="$HOME/escritura"
PANDOC_DIR="$HOME/.local/share/pandoc"
NVIM_DIR="$HOME/.config/nvim"
BIB="$HOME/bibliografia/biblioteca.bib"

ok=0; mal=0; aviso=0
bien()  { printf '  \033[32m✓\033[0m %s\n' "$1"; ok=$((ok+1)); }
fallo() { printf '  \033[31m✗\033[0m %s\n' "$1"; [ -n "$2" ] && printf '      → %s\n' "$2"; mal=$((mal+1)); }
ojo()   { printf '  \033[33m!\033[0m %s\n' "$1"; [ -n "$2" ] && printf '      → %s\n' "$2"; aviso=$((aviso+1)); }
titulo(){ printf '\n\033[1m%s\033[0m\n' "$1"; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

titulo "1. Programas"
for p in git python3 nvim pandoc typst hugo; do
  if command -v "$p" >/dev/null 2>&1; then
    case "$p" in
      git)     v=$(git --version | awk '{print $3}') ;;
      python3) v=$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])') ;;
      nvim)    v=$(nvim --version | head -1 | awk '{print $2}') ;;
      pandoc)  v=$(pandoc --version | head -1 | awk '{print $2}') ;;
      typst)   v=$(typst --version | awk '{print $2}') ;;
      hugo)    v=$(hugo version | grep -o 'v[0-9.]*' | head -1) ;;
    esac
    bien "$p $v"
  else
    case "$p" in
      typst) fallo "typst no se encuentra" "si está en ~/.local/bin: echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc && source ~/.bashrc" ;;
      *)     fallo "$p no está instalado" "ver la sección del tutorial para este equipo" ;;
    esac
  fi
done
if command -v nvim >/dev/null 2>&1; then
  menor=$(nvim --headless -c 'lua io.write(vim.version().minor)' -c 'qa!' 2>/dev/null)
  [ -n "$menor" ] && [ "$menor" -lt 12 ] && fallo "Neovim es anterior a 0.12" "sudo apt remove neovim; hash -r; y repetir la instalación oficial"
fi
if command -v pandoc >/dev/null && ! pandoc --version | grep -qi 'lua'; then ojo "Pandoc sin Lua: los filtros no funcionarán"; fi
if hugo version 2>/dev/null | grep -q extended; then bien "Hugo es la versión extended"
elif command -v hugo >/dev/null; then ojo "Hugo no es la versión extended" "algunos temas la necesitan"; fi
if command -v wl-copy >/dev/null || command -v xclip >/dev/null || command -v termux-clipboard-set >/dev/null || [ "$(uname)" = Darwin ]; then
  bien "portapapeles disponible para Neovim"
else ojo "sin portapapeles del sistema" "sudo apt install wl-clipboard"; fi

titulo "2. GitHub"
salida=$(ssh -o BatchMode=yes -o ConnectTimeout=10 -T git@github.com 2>&1)
if echo "$salida" | grep -q "successfully authenticated"; then
  bien "SSH con GitHub: $(echo "$salida" | grep -o 'Hi [^!]*')"
else
  fallo "SSH con GitHub no funciona sin pedir nada" "abre una terminal nueva (keychain pide la frase una vez) o revisa la clave: ssh -T git@github.com"
fi

titulo "3. Repositorios"
revisa() {  # nombre ruta
  local n="$1" r="$2"
  if [ ! -d "$r" ]; then fallo "$n: falta ($r)" "clonarlo, ver el tutorial"; return; fi
  if ! git -C "$r" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    fallo "$n: la carpeta existe pero no es un clon de git ($r)"; return; fi
  if ! git -C "$r" remote get-url origin >/dev/null 2>&1; then
    ojo "$n: no tiene remoto origin"; return; fi
  git -C "$r" fetch -q 2>/dev/null
  local cambios delante detras
  cambios=$(git -C "$r" status --porcelain | wc -l | tr -d ' ')
  delante=$(git -C "$r" rev-list --count '@{u}..HEAD' 2>/dev/null || echo "?")
  detras=$(git -C "$r" rev-list --count 'HEAD..@{u}' 2>/dev/null || echo "?")
  if [ "$cambios$delante$detras" = "000" ]; then bien "$n al día"
  else ojo "$n: $cambios cambios sin guardar, $delante por subir, $detras por traer" "aldia"; fi
}
revisa "Neovim (config)"  "$NVIM_DIR"
revisa "pandoc-config"    "$PANDOC_DIR"
revisa "bibliografia"     "$HOME/bibliografia"
revisa "academic-writing" "$ESC/academic-writing"
revisa "blog"             "$ESC/blog"
if [ -d "$ESC/blog" ] && [ -f "$ESC/blog/.gitmodules" ]; then
  if git -C "$ESC/blog" submodule status | grep -q '^-'; then
    fallo "el tema del blog no está descargado" "cd ~/escritura/blog && git submodule update --init --recursive"
  else bien "tema del blog presente"; fi
fi

titulo "4. aldia y checkin"
AW="$ESC/academic-writing"
for s in aldia checkin; do
  [ -f "$AW/herramientas/$s.py" ] || { fallo "falta herramientas/$s.py"; continue; }
  if grep -qs "$s" "$HOME/.bashrc" "$HOME/.zshrc" 2>/dev/null; then bien "$s instalado en el arranque de la terminal"
  else fallo "$s no está instalado" "python3 $AW/herramientas/$s.py --instalar && source ~/.bashrc"; fi
done
if [ -f "$AW/.gitattributes" ]; then
  n=$(grep -c 'merge=union' "$AW/.gitattributes")
  [ "$n" -ge 4 ] && bien ".gitattributes con $n reglas merge=union" || ojo ".gitattributes solo tiene $n reglas merge=union" "sección 1 del tutorial, «The shared files in notas/»"
else ojo "academic-writing no tiene .gitattributes" "sección 1 del tutorial, «The shared files in notas/»"; fi

titulo "5. Neovim"
if command -v nvim >/dev/null && [ -d "$NVIM_DIR" ]; then
  errores=$(nvim --headless -c 'qa!' 2>&1 | grep -v '^$')
  if [ -z "$errores" ]; then bien "la configuración carga sin errores"
  else fallo "la configuración da errores al arrancar:" "$(echo "$errores" | head -3)"; fi
  if grep -rqs "escritura-academica" "$NVIM_DIR"; then
    fallo "la config aún apunta a escritura-academica" "cambiar por academic-writing en: $(grep -rls escritura-academica "$NVIM_DIR" | head -1)"
  fi
  [ -f "$AW/herramientas/plantillas/pieza.md" ] && bien "plantilla de pieza presente" || ojo "no hay herramientas/plantillas/pieza.md" ":Pieza no podrá poner la cabecera"
fi

titulo "6. Bibliografía y Pandoc"
if [ -s "$BIB" ]; then
  nref=$(grep -c '^@' "$BIB")
  bien "biblioteca.bib con $nref referencias (actualizada: $(date -r "$BIB" '+%Y-%m-%d' 2>/dev/null))"
  CLAVE=$(grep -m1 -o '^@[A-Za-z]*{[^,]*' "$BIB" | sed 's/^@[A-Za-z]*{//')
else
  fallo "no hay $BIB" "git clone git@github.com:emilioluque/bibliografia.git ~/bibliografia"
fi
ls "$PANDOC_DIR"/defaults/*.yaml >/dev/null 2>&1 && bien "defaults de Pandoc: $(ls "$PANDOC_DIR"/defaults/*.yaml | xargs -n1 basename | sed 's/.yaml//' | tr '\n' ' ')" \
  || fallo "no hay defaults en $PANDOC_DIR/defaults"

if command -v pandoc >/dev/null && [ -n "$CLAVE" ]; then
  printf -- '---\ntitle: "Prueba"\nlang: es\n---\n\nUna frase con una cita [@%s].\n' "$CLAVE" > "$TMP/prueba.md"
  for d in articulo-docx articulo-pdf; do
    [ -f "$PANDOC_DIR/defaults/$d.yaml" ] || { ojo "no existe el defaults $d"; continue; }
    ext=${d#articulo-}
    log=$( (cd "$TMP" && pandoc prueba.md -d "$d" -o "prueba.$ext") 2>&1 )
    if [ -s "$TMP/prueba.$ext" ]; then
      if echo "$log" | grep -qi "citation.*not found"; then fallo "$d se genera, pero la cita [@$CLAVE] no se resuelve" "revisar la ruta de bibliography en el defaults"
      else bien "$d: documento generado con la cita resuelta"; fi
    else
      fallo "$d no genera el documento" "$(echo "$log" | head -2)"
    fi
  done
fi

titulo "7. Blog"
if command -v hugo >/dev/null && [ -d "$ESC/blog" ]; then
  log=$( (cd "$ESC/blog" && hugo --quiet --destination "$TMP/sitio") 2>&1 )
  if [ -f "$TMP/sitio/index.html" ]; then bien "el blog se construye (borradores excluidos, como en Cloudflare)"
  else fallo "el blog no se construye" "$(echo "$log" | head -2)"; fi
fi

titulo "8. Zotero"
if [ -x /opt/zotero/zotero ] || command -v zotero >/dev/null 2>&1; then
  bien "Zotero instalado (recuerda: en este equipo, sin exportación automática)"
else
  ojo "Zotero no está instalado" "opcional aquí: la bibliografía llega por git"
fi

printf '\n\033[1mResultado:\033[0m %d bien, %d avisos, %d fallos\n' "$ok" "$aviso" "$mal"
[ "$mal" -eq 0 ]
