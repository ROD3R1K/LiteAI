# Cómo dejar la notebook como estaba

LiteAI no cambia cómo arranca la notebook: sin el pendrive, arranca Windows como siempre.
Lo único que se cambia en el disco interno es la partición **LITEAI-DATOS** (creada con `preparar-disco`).

## Devolverle el espacio a Windows (2 minutos)

1. En Windows: clic derecho en el botón Inicio → **Administración de discos**.
2. Clic derecho en la partición **LITEAI-DATOS** (o la de ~56 GB sin letra, junto a C:) → **Eliminar volumen** → **Sí**.
   Se borra todo lo que guardó Studio (modelos, series). Copia antes lo que quieras conservar.
3. Clic derecho en **Windows (C:)** → **Extender volumen** → Siguiente → Siguiente → **Finalizar**.

C: vuelve a tener el mismo tamaño que antes. Funciona porque el espacio estaba justo a continuación de C:.

## Lo demás

- **Secure Boot:** se puede volver a activar en la BIOS (Esc → F10 → Configuración del sistema → Opciones de
  arranque → marcar Arranque seguro). Pedirá un código de confirmación igual que al desactivarlo.
- **Inicio rápido / hibernación:** en Windows, `cmd` como administrador → `powercfg /h on`.
- **El pendrive:** se puede formatear desde Windows como cualquier otro (en Administración de discos, borrar sus
  dos particiones y crear una nueva), o volver a grabarlo con Rufus.
