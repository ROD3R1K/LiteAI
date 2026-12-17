# Al iniciar en la pantalla 1: elegir escritorio o modo servidor
[ -f ~/.bashrc ] && . ~/.bashrc

if [ -z "$DISPLAY" ] && [ -z "$LITEAI_SIN_MENU" ] && [ -t 0 ] && [ "$(tty)" = "/dev/tty1" ]; then
  clear
  echo "=============================================="
  echo "   LiteAI"
  echo "=============================================="
  echo "  [Enter] o esperar 5 s -> Escritorio"
  echo "  [s]                   -> Modo servidor (sin escritorio,"
  echo "                           maxima RAM, controlar desde el celu)"
  echo "  [t]                   -> Solo terminal"
  echo "=============================================="
  read -r -t 5 -n 1 opcion
  echo
  case "$opcion" in
    s|S) exec modo-servidor ;;
    t|T) echo "Escribe 'startx' para abrir el escritorio." ;;
    *)   exec startx -- -nolisten tcp >/dev/null 2>&1 ;;
  esac
fi
