# Cómo dejar la notebook como estaba

LiteAI no cambia cómo arranca la notebook: sin el pendrive, arranca Windows como siempre.
Lo único que se cambia en el disco interno es la partición **LITEAI-DATOS** (creada con `preparar-disco`), donde
LiteAI guarda todo lo que escribe. El pendrive solo pone en marcha el sistema.

## Devolverle el espacio a Windows (2 minutos)

1. En Windows: clic derecho en el botón Inicio → **Administración de discos**.
2. Clic derecho en la partición **LITEAI-DATOS** (o la de ~56 GB sin letra, junto a C:) → **Eliminar volumen** → **Sí**.
   Se borra todo lo que guardó Studio (modelos, series). Copia antes lo que quieras conservar.
3. Clic derecho en **Windows (C:)** → **Extender volumen** → Siguiente → Siguiente → **Finalizar**.

C: vuelve a tener el mismo tamaño que antes. Funciona porque el espacio estaba justo a continuación de C:.

## Que el pendrive vuelva a funcionar solo (opcional)

Después de borrar LITEAI-DATOS, el pendrive arranca igual, pero sin guardar nada entre arranques. Para que vuelva a
usar su propia persistencia (la que tenía antes de `preparar-disco`), en Windows:

1. Abre el pendrive (unidad **LITEAI**) → carpeta `boot\grub` → abre `grub.cfg` con el Bloc de notas.
2. Borra el texto ` persistence-label=LITEAI-DATOS` (con el espacio de adelante) y guarda.

(También quedó una copia del archivo original: `grub.cfg.antes-de-liteai-datos`.)

## Lo demás

- **Secure Boot:** se puede volver a activar en la BIOS (Esc → F10 → Configuración del sistema → Opciones de
  arranque → marcar Arranque seguro). Pedirá un código de confirmación igual que al desactivarlo.
- **Inicio rápido / hibernación:** en Windows, `cmd` como administrador → `powercfg /h on`.
- **El pendrive:** se puede formatear desde Windows como cualquier otro (en Administración de discos, borrar sus
  dos particiones y crear una nueva), o volver a grabarlo con Rufus.
