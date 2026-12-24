# Guía para auditar

Editor de fotos (PySide6 + OpenCV) para las cámaras Sony DSC-W650 y DSC-T20.

- `motor/`: procesamiento sin interfaz. Empezar por `archivo.py` (abrir y exportar) y `linea_sensor.py`.
- `interfaz/`: ventana, panel y lupa.
- `automatico.py`: al conectar la tarjeta copia, edita y sube a Google Drive con rclone (systemd de usuario).
- Pruebas: `pip install -r requirements.txt -r requirements-tests.txt` y `python -m pytest`.
  Las de fotos reales se saltan: esas fotos son personales y no están en el repositorio.

## Problemas conocidos

1. **Colores intensos quemados.** El Auto (`ajustes.calcular_auto`) cuida los blancos, pero no los
   canales por separado: un amarillo vivo pasó de 7 % a 76 % de píxeles con un canal al tope.
2. **Rastro de la línea del sensor.** En zonas lisas y oscuras queda un punteado tenue que el
   contraste y la nitidez realzan.
3. **Línea junto a un borde claro.** En ventanas con borde real se resta solo la cantidad
   calibrada, y a veces no alcanza.
4. Algunos zooms de `motor/linea_calibracion.json` están medidos con una sola foto.
5. `abrir.bat` no se ha probado en Windows.

## Qué revisar

Pérdida de datos (nunca se deben modificar los originales ni la tarjeta), conservación del EXIF,
errores de `automatico.py` si se desconecta la tarjeta o internet, y calidad de imagen.
