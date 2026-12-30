# Traductor en vivo para Android (inglés ↔ español)

La misma app de Windows en el teléfono: subtítulos en español y voz en tus audífonos mientras alguien habla en inglés, conversaciones en los dos sentidos y traducción de texto escrito y de fotos. Es gratis y el sonido **no sale del teléfono**.

Necesita Android 10 o más nuevo y unos 600 MB libres.

## Instalar

1. Descarga `TraductorEnVivo.apk` desde **Releases**, en la página del proyecto, y ábrelo en el teléfono.
2. Android preguntará si confías en la app con la que lo abriste (Chrome, Archivos…). Permite **instalar apps desconocidas** solo para esta vez.
3. Si Play Protect avisa, elige **Más detalles → Instalar de todas formas**. Avisa porque la app no viene de la tienda.

La primera vez que pulses Iniciar descarga unos 220 MB, y otros 305 MB la primera vez que uses Conversación u oigas en inglés. Mejor con wifi. Después funciona sin internet.

## Uso

1. Elige **qué quieres traducir**, en los cinco botones de arriba:
   - **Micrófono:** alguien habla cerca de ti.
   - **Vídeos:** lo que suena en otras apps (YouTube, Chrome…). Android pregunta si quieres compartir la pantalla: acepta. La app solo usa el sonido, y baja un poco el vídeo mientras habla la voz (se puede quitar en Opciones).
   - **Conversación:** hablas con otra persona (más abajo).
   - **Escribir:** escribes o pegas un texto (más abajo).
   - **Cámara:** tomas una foto de un cartel, un menú o una hoja (más abajo).
2. **Idioma de la traducción:** elige en qué idioma quieres oírla. Con **español**, traduce lo que dicen en inglés; con **inglés**, lo que dicen en español. En **La voz suena por**, elige tus audífonos y pulsa **Probar**.
3. En **Opciones → Elegir la voz** escuchas y eliges las voces que ya tiene tu teléfono.
4. Pulsa **Iniciar**. Si sales a otra app, los subtítulos quedan en una **ventanita flotante** que puedes mover y agrandar. Si la cierras, la app deja de escuchar.
5. **Toca una frase** para oírla otra vez. Mantenla pulsada para copiarla. En **Opciones** puedes copiar, compartir o borrar la conversación.
6. **A−** y **A+** cambian el tamaño de la letra. **Ocultar ajustes** deja más sitio para leer; **Mostrar ajustes** los devuelve.

En **Opciones → Elegir el micrófono** puedes usar otro micrófono.

Si se desconectan los audífonos, la app se pausa para que nadie más oiga la voz.

Para **cerrar del todo**, quita la app de «recientes» o toca **Cerrar** en la notificación. En horizontal se ve como en Windows.

Texto **naranja**: provisional. Texto **negro**: frase terminada.

### Conversación

Pulsa **Conversación** y elige tu idioma y tus audífonos. Tú oyes la traducción por los audífonos, y la otra persona oye la suya por el altavoz del teléfono. Hablen **por turnos**, con una pausa corta. La app reconoce sola el idioma.

Si la voz suena por el altavoz, la app no escucha mientras habla: espera a que se quite el aviso.

**Abrir la pantalla cara a cara** parte la pantalla en dos: la mitad de arriba se gira para que la otra persona lea en su idioma, y la de abajo queda en el tuyo.

### Escribir

Pulsa **Escribir**, escribe o pega un texto y pulsa **Traducir**. Reconoce solo si está en español o en inglés y lo pasa al otro idioma, aunque escribas sin tildes. Si se equivoca, elige el idioma arriba.

Después puedes oír la traducción, copiarla o compartirla. Mientras escribes, la app no escucha.

### Cámara

Pulsa **Cámara**, apunta al texto y pulsa **Tomar foto**, o elige una con **Galería**. La traducción sale encima del texto de la foto. Amplíala con dos dedos o con dos toques.

**Ver original** quita y pone la traducción. También puedes oírla o copiarla. Funciona mejor con letra impresa, buena luz y el teléfono quieto; con letra a mano puede fallar.

La foto se lee y se traduce dentro del teléfono: no se guarda ni se envía.

## Diferencias con Windows

- No están los botones de minimizar, maximizar y cerrar: en el teléfono se usan los gestos de Android.
- La cámara solo está en el teléfono.
- No hay menú «Precisión»: en el teléfono hay un solo nivel.
- En lugar de Ctrl+Alt+P, se pausa desde la notificación o la ventanita flotante.
- El micrófono de los audífonos Bluetooth no aparece: al usarlo, Android baja la calidad y corta la voz.

## Si algo falla

| Problema | Solución |
|---|---|
| Un vídeo no se traduce | Su app no permite que otras la escuchen (Netflix y otras de pago). Las llamadas tampoco se pueden escuchar |
| No oigo la voz | Sube el volumen multimedia, elige tus audífonos y pulsa Probar |
| No hay voz en español | Opciones → Instalar más voces → instala español |
| Se para al bloquear la pantalla | Con vídeos es normal: Android 15 o más nuevo corta el sonido compartido. Con el micrófono, prueba Ajustes → Batería → Traductor en vivo → Sin restricciones |
| La app se cierra sola | Opciones → Compartir el registro de errores |

**Privacidad:** pide permiso antes de guardar conversaciones de otras personas y no lo uses con datos de clientes, tampoco en fotos.

Para leer el texto de las fotos, la app usa una pieza de Google (ML Kit). Trabaja dentro del teléfono, pero puede enviar a Google [datos técnicos de uso](https://developers.google.com/ml-kit/android-data-disclosure), como el modelo del teléfono y la versión de la app. Nunca envía la foto ni el texto.

**Límites:** puede equivocarse, sobre todo con frases hechas, nombres propios y términos técnicos. No la uses para notas clínicas ni para decisiones médicas o legales.

## Para programadores

`gradle :app:assembleRelease` crea el APK. `probar.sh` prueba la app en un teléfono simulado. La clave que firma las versiones oficiales no está aquí, así que tu APK no se instala encima del oficial: desinstala antes el otro.

## Licencias

Voz a texto: [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0) y modelos [Kroko ASR](https://huggingface.co/Banafo/Kroko-ASR) (CC BY-SA). Traducción: [Opus-MT](https://github.com/Helsinki-NLP/Opus-MT), Universidad de Helsinki (Apache 2.0). Pausas: Silero VAD (MIT). Texto de las fotos: [ML Kit](https://developers.google.com/ml-kit/terms), de Google. No es software libre, pero es gratis.
