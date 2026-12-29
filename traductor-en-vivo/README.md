# Traductor en vivo (inglés ↔ español)

Muestra subtítulos en español mientras alguien habla en inglés, y traduce conversaciones en los dos sentidos. Es gratis y el audio **no sale de tu PC**.

## Abrir la app

**Forma fácil:** descarga `TraductorEnVivo.exe` desde **Releases**, en la página del proyecto, y ábrelo. No necesita Python ni instalación. Si Windows muestra «Windows protegió su PC», pulsa **Más información → Ejecutar de todas formas**.

**Desde el código:**

1. Instala **Python 3.12 o 3.13 (64 bits)** desde <https://www.python.org/downloads/> y marca **Add python.exe to PATH**.
2. Descarga este proyecto en ZIP, haz clic derecho sobre él y elige **Extraer todo**. No abras los archivos desde dentro del ZIP: no funciona.
3. Abre la carpeta `traductor-en-vivo` y haz doble clic en **iniciar.bat**.

La primera vez que pulses Iniciar descarga los modelos (unos 800 MB). Después funciona sin internet.

## Uso

1. **Escuchar:** pulsa el botón de lo que quieres traducir. Cada uno recuerda su propio aparato.
   - **Micrófono:** conversaciones en persona.
   - **Audio del sistema:** lo que suena en tu PC (Zoom, Meet, Teams, YouTube). Elige el aparato por el que suena el vídeo.
2. **Oír la traducción por:** elige tus audífonos, u otra salida, para escuchar la voz en español. Pulsa **Probar** para comprobar que se oye. Con «Sin voz» solo hay subtítulos.
3. Pulsa **Iniciar** o **Ctrl+Alt+P**, que funciona desde cualquier programa.

**Para que no se crucen las voces**, el vídeo debe sonar por un aparato (la bocina) y la traducción por otro (los audífonos). Si usas el mismo, la app deja de escuchar mientras habla la voz.

Con audífonos Bluetooth, evita usar también su micrófono: Windows cambia de modo y puede cortar el sonido.

Texto **naranja**: provisional, puede cambiar. Texto **negro**: frase terminada. Las barras muestran si entra y sale sonido.

Puedes subir a releer sin que el texto se mueva. **Ir a lo último** vuelve al final.

Arriba a la derecha puedes **minimizar, maximizar o cerrar**. Minimizada, la app sigue traduciendo. También puedes agrandarla desde cualquier borde o con doble clic en la barra naranja. Abajo se ve el retraso.

### Conversación (español ↔ inglés)

1. Pulsa **Conversación**, arriba. La primera vez descarga otro modelo (unos 150 MB).
2. En **Oír el español por**, elige tus audífonos. En **Oír el inglés por**, elige la bocina, para que te oiga la otra persona.
3. Pulsa **Iniciar** y hablen **por turnos**, con una pausa corta entre uno y otro.

La app reconoce sola el idioma. Lo que dices en español sale a la derecha. Con frases de menos de 2 segundos puede confundirse de idioma. Usa el micrófono de la computadora, no el de los audífonos Bluetooth. Mientras suena el inglés por la bocina, la app no escucha.

Solo funciona con el micrófono: en una llamada, la otra persona no oye la traducción.

### Opciones

| Opción | Para qué sirve |
|---|---|
| Mostrar el texto original | Quita o pone el texto pequeño |
| Guardar la conversación en .txt | Viene apagado. Crea un archivo en `Documentos\Traductor en vivo` |
| No escuchar mientras habla la voz | Evita que la app se traduzca a sí misma. **Mientras habla la voz se pierde lo que diga la otra persona** |
| Precisión | Rápido, Equilibrado o Preciso |
| Velocidad de la voz | Pausada, Normal o Rápida. Si se atrasa, acelera un poco y vuelve sola a su ritmo |

**Privacidad:** pide permiso antes de guardar conversaciones de otras personas y no lo uses con datos de clientes.

**Límites:** puede equivocarse, sobre todo con frases hechas, nombres propios y términos técnicos. No la uses para notas clínicas ni para decisiones médicas o legales.

## Si algo falla

| Problema | Solución |
|---|---|
| No abre el micrófono | Configuración → Privacidad y seguridad → Micrófono → permite las aplicaciones de escritorio |
| El audio del sistema no muestra nada | Elige el dispositivo por el que estás escuchando |
| No aparece un aparato recién conectado | Opciones → Buscar dispositivos de nuevo |
| No oigo la voz | Elige tus audífonos en «Oír la traducción por» y pulsa Probar. Si aparecen dos veces, prueba la otra |
| No hay voz en español o en inglés | Configuración → Hora e idioma → Voz → Agregar voces → el idioma que falta |
| La voz se salta una frase | Hablan más rápido de lo que la voz puede decir. El texto sale completo |
| El retraso pasa de 3 segundos | Conecta el cargador, cierra programas o elige Precisión → Rápido |
| La app se cierra sola | Opciones → Abrir la carpeta del registro de errores, y envía `errores.txt` |
| No carga los modelos | Revisa internet y pulsa Iniciar otra vez |

Los ajustes se guardan en `%LOCALAPPDATA%\TraductorEnVivo\config.json`.

## Licencias

El modelo de traducción NLLB-200 (Meta) es solo para uso **no comercial** (CC BY-NC 4.0).
