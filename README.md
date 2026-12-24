# Editor Digicam

Editor de fotos para cámaras compactas CCD (Sony DSC-W650 y DSC-T20). Realza las
fotos sin perder su aspecto original y quita la línea del sensor de la W650.
Funciona en tu computadora, sin subir nada a internet.

**Tus fotos originales nunca se modifican.** Las editadas van a una carpeta
`editadas` al lado de las originales.

## Instalar en Windows (una sola vez)

1. **Instala Python.** Entra a <https://www.python.org/downloads/windows/> y descarga
   la versión más nueva de 64 bits. Al abrir el instalador, marca la casilla
   **"Add python.exe to PATH"** y luego "Install Now".
2. **Copia la carpeta** `EditorDigicam` a tu computadora, por ejemplo al Escritorio.
   Si la tienes en un ZIP: clic derecho → "Extraer todo".
3. **Doble clic en `abrir.bat`.** La primera vez descarga lo necesario (unos minutos,
   con internet). Después abre directo y sin internet.

Si Windows muestra "Windows protegió su PC": "Más información" → "Ejecutar de todas formas".

**En Linux:** ejecuta `./abrir.sh`.

## Usar

1. **Abrir carpeta** y elige dónde están las fotos (en la tarjeta: `DCIM/100MSDCF`).
   Es más rápido si primero las copias a la computadora.
2. Elige un **estilo**, pulsa **Auto** o mueve los deslizadores. Doble clic en un
   deslizador lo vuelve a cero.
3. Mantén apretado **Mantener para ver original** (o la barra espaciadora) para comparar.
   Doble clic en la foto la muestra al 100%; arrastra para recorrerla.
4. **Aplicar a todas** copia esos ajustes a toda la carpeta.
5. **Exportar esta** o **Exportar todas**.

Los ajustes se guardan solos en un archivo junto a cada foto (`DSC00001.JPG.json`).
Si lo borras, la foto vuelve a cero. Un punto ● marca las fotos con ajustes.

### Formatos

| Formato | Cuándo usarlo |
|---|---|
| JPG calidad 98 | Para casi todo. La diferencia no se ve. |
| TIFF 16 bits | Para seguir editando en otro programa. Archivos muy grandes. |
| PNG 16 bits | Igual, sin pérdida. |
| Instagram: publicación | 1080 px de ancho, sin recortar las fotos 3:4 ni 4:3. |
| Instagram: historia (según cada foto) | 1080 × 1920, como elegiste en cada foto (ver abajo). |
| Instagram: historia, todas recortadas | 1080 × 1920, recortando todas aunque no lo hayas elegido. |

**Historias:** al final del panel, en *Historia de Instagram*, elige para cada foto
*Completa con fondo desenfocado* o *Recortar para llenar la pantalla*. El recuadro celeste
muestra lo que queda: arrástralo sobre la foto o usa el deslizador.

Las copias para Instagram van a `editadas/instagram`. Pásalas al teléfono por cable,
Google Drive o como documento de WhatsApp; enviadas como foto pierden calidad.

### Auto y tonos de piel

- **Auto** ajusta negros, blancos y balance. Si la foto está oscura (mediana de luz menor a
  90 de 255), aclara sombras y medios hasta cerca de 110 sin tocar las luces. En fotos casi
  negras se queda antes, para no sacar ruido.
- **Cuidar los tonos de piel** busca caras y ahí deja el color del estilo a la mitad, con
  menos contraste y blancos. Viene activado y se puede apagar en cada foto.

### Estilos propios

Mueve los deslizadores y pulsa **Guardar estilo…**. Con el nombre de uno existente,
lo reemplaza. Están en la carpeta `estilos`.

## Automático al conectar la tarjeta (solo Linux)

Con `./instalar-automatico.sh` activado, basta conectar la tarjeta de la W650 o la T20:

1. Copia las fotos nuevas a `Imágenes/Digicam`, por fecha. En la tarjeta no toca nada.
2. Las edita con **Y2K con flash** o **Y2K de día**, según si disparó el flash.
3. Sube a Google Drive, en `Fotos Digicam`, **solo las marcadas con «Subir a Drive»** en el
   panel del editor, separado según el uso: `Para publicar`,
   `Para historias` y `Tamaño completo`. El nombre dice la fecha y la cámara, por ejemplo
   `2026-12-23 W650 00067.jpg`. Si el reloj de la cámara se reinició (dice 2007), queda
   como `T20 08418 (sin fecha).jpg`. Sin internet, reintenta cada 10 minutos.

Un aviso dice cuándo puedes expulsar la tarjeta. Para cambiar una foto, abre
`Imágenes/Digicam` en el editor y expórtala otra vez: se sube la próxima vez que
conectes la tarjeta. Para desactivarlo: `./instalar-automatico.sh quitar`.

## La línea del sensor de la W650

Se corrige sola en las fotos de la DSC-W650. Si una foto no tiene la línea, no se toca.

- **Posición fija.** No se busca en cada foto. La columna dañada es siempre la misma, pero
  la cámara corrige la distorsión del lente y la deja como una curva suave que depende solo
  del zoom. Está medida una vez para cada zoom en `motor/linea_calibracion.json`, y en cada
  foto se acepta como máximo 1 px de diferencia.
- **Ancho fijo.** Se corrigen 2 px a cada lado del centro. A ISO 3200, donde la cámara junta
  píxeles, 6. El tinte magenta que deja el JPG se quita hasta 4 px más allá, sin tocar la luz.
- **Se resta, no se rellena.** Mide cuánto suma la línea en ventanas de 32 px de alto y resta
  solo eso, así que bordes, hojas y grano quedan como estaban. Solo se interpola donde la
  línea llegó al blanco total.
- **Bordes reales.** Donde hay un borde vertical pegado a la línea no se mide nada de esa
  zona: se resta solo la cantidad medida en el resto de la foto.
- **Revisar con lupa 4×** muestra el antes y el después. Puedes mover la corrección
  1 px o cambiar el ancho. "Realzar para revisar" exagera el
  contraste solo en esa ventana.
- Si la foto perdió sus datos EXIF (por ejemplo, por WhatsApp), marca **Quitar la línea** a mano.

## Problemas

- **No abre:** borra la carpeta `.venv-win` y vuelve a hacer doble clic en `abrir.bat`.
- **Errores:** el detalle queda en `errores.txt`.
- **"No se pudieron guardar los ajustes":** la tarjeta está protegida o llena. Copia
  las fotos a la computadora.

## Para quien programa

La detección de caras usa YuNet, de OpenCV Zoo (licencia MIT, en `motor/modelos`).

`motor/` procesa las imágenes y no depende de la ventana; `interfaz/` es la ventana.

    pip install -r requirements-tests.txt
    python -m pytest
