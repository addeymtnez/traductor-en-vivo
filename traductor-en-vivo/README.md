# Traductor en vivo (inglés ↔ español)

Muestra subtítulos y habla en español mientras alguien habla en inglés, o al revés, y traduce conversaciones en los dos sentidos y texto escrito. Es gratis y el audio **no sale de tu PC**.

## Abrir la app

**Forma fácil:** descarga `TraductorEnVivo.exe` desde **Releases**, en la página del proyecto, y ábrelo. No necesita Python ni instalación. Si Windows muestra «Windows protegió su PC», pulsa **Más información → Ejecutar de todas formas**.

**Desde el código:**

1. Instala **Python 3.12 o 3.13 (64 bits)** desde <https://www.python.org/downloads/> y marca **Add python.exe to PATH**.
2. Descarga este proyecto en ZIP, haz clic derecho sobre él y elige **Extraer todo**. No abras los archivos desde dentro del ZIP: no funciona.
3. Abre la carpeta `traductor-en-vivo` y haz doble clic en **iniciar.bat**.

La primera vez que pulses Iniciar descarga los modelos (unos 800 MB). Después funciona sin internet.

## Uso

1. **Qué quieres traducir:** pulsa uno de los cuatro botones.
   - **Micrófono:** alguien habla cerca de ti.
   - **Vídeos:** lo que suena en tu PC (YouTube, Zoom, Meet, Teams). El vídeo puede estar en cualquier ventana: la app escucha el sonido, no la imagen.
   - **Conversación:** dos personas, una en español y otra en inglés.
   - **Escribir:** un texto que escribes o pegas.
2. **Idioma de la traducción:** «Oír en español» traduce del inglés. «Oír en inglés» traduce del español; la primera vez descarga otro modelo (unos 150 MB).
3. **La voz suena por:** elige tus audífonos u otra salida y pulsa **Probar**. «Automático» usa la salida de Windows. Con «Sin voz» solo hay subtítulos.
4. Pulsa **Iniciar** o **Ctrl+Alt+P**, que funciona desde cualquier programa.

**Para que no se crucen las voces**, el vídeo debe sonar por un aparato (la bocina) y la traducción por otro (los audífonos). Si usas el mismo, la app deja de escuchar mientras habla la voz.

Con audífonos Bluetooth, evita usar también su micrófono: Windows cambia de modo y puede cortar el sonido. Si se desconectan y la salida es «Automático», la app se pausa para que nadie más oiga la voz.

Texto **naranja**: provisional, puede cambiar. Texto **negro**: frase terminada. **Haz clic en una frase** para volver a oírla, o clic derecho para copiarla. Las barras muestran si entra y sale sonido.

Puedes subir a releer sin que el texto se mueva. **Ir a lo último** vuelve al final.

**Ocultar ajustes** deja solo los subtítulos, para ponerlos encima de un vídeo. Puedes minimizar, maximizar o cerrar arriba a la derecha, y agrandar la ventana desde cualquier borde. Minimizada, sigue traduciendo.

### Conversación

Pulsa **Conversación**, luego **Iniciar**, y hablen **por turnos**, con una pausa corta entre uno y otro. Tú oyes la traducción por la salida elegida y la otra persona, por la bocina de la PC. Para cambiar esa bocina: Opciones → Bocina para la otra persona.

**Vista para dos** parte la ventana en dos: cada persona lee en su idioma.

La app reconoce sola el idioma. Con frases de menos de 2 segundos puede confundirse. Usa el micrófono de la computadora, no el de los audífonos Bluetooth. Mientras suena la voz, la app no escucha.

Solo funciona con el micrófono: en una llamada, la otra persona no oye la traducción.

### Escribir

Pulsa **Escribir**, escribe o pega un texto y pulsa **Traducir** o **Ctrl+Intro**. Reconoce solo si está en español o en inglés y lo pasa al otro idioma, aunque escribas sin tildes. Si se equivoca, elige el idioma arriba.

Después puedes oír la traducción o copiarla. Mientras escribes, la app no escucha.

### Opciones

| Opción | Para qué sirve |
|---|---|
| Mostrar el texto original | Quita o pone el texto pequeño |
| Guardar la conversación en .txt | Viene apagado. Crea un archivo en `Documentos\Traductor en vivo` |
| No escuchar mientras habla la voz | Evita que la app se traduzca a sí misma. **Mientras habla la voz se pierde lo que diga la otra persona** |
| Bajar el vídeo mientras habla la voz | Baja los demás programas y luego los deja como estaban |
| Precisión | Rápido, Equilibrado o Preciso |
| Velocidad de la voz | Pausada, Normal o Rápida. Si se atrasa, acelera un poco y vuelve sola a su ritmo |
| Voz en español / Voz en inglés | Elige entre las voces de Windows. Al elegir una, oyes una muestra |
| Bocina para la otra persona | Por dónde oye la otra persona en una conversación |
| Instalar más voces | Abre los ajustes de voz de Windows |
| Copiar, Guardar una copia, Borrar | Para la conversación que ves en pantalla |

**Privacidad:** pide permiso antes de guardar conversaciones de otras personas y no lo uses con datos de clientes.

**Límites:** puede equivocarse, sobre todo con frases hechas, nombres propios y términos técnicos. No la uses para notas clínicas ni para decisiones médicas o legales.

## Si algo falla

| Problema | Solución |
|---|---|
| No abre el micrófono | Configuración → Privacidad y seguridad → Micrófono → permite las aplicaciones de escritorio |
| «Vídeos» no muestra nada | Pulsa **Iniciar** y pon a sonar el vídeo. La app busca sola por dónde suena; si no lo encuentra, elígelo en «El vídeo suena por» |
| No aparece un aparato recién conectado | Opciones → Buscar dispositivos de nuevo |
| No oigo la voz | Elige tus audífonos en «La voz suena por» y pulsa Probar. Si aparecen dos veces, prueba la otra |
| No hay voz en español o en inglés | Opciones → Instalar más voces → Agregar voces → el idioma que falta |
| La voz se salta una frase | Hablan más rápido de lo que la voz puede decir. El texto sale completo |
| El retraso pasa de 3 segundos | Conecta el cargador, cierra programas o elige Precisión → Rápido |
| La app se cierra sola | Opciones → Abrir la carpeta del registro de errores, y envía `errores.txt` |
| No carga los modelos | Revisa internet y pulsa Iniciar otra vez |

Los ajustes se guardan en `%LOCALAPPDATA%\TraductorEnVivo\config.json`.

## Licencias

El modelo de traducción NLLB-200 (Meta) es solo para uso **no comercial** (CC BY-NC 4.0).
