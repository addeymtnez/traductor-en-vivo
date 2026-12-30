package app.traductorenvivo

import android.accessibilityservice.AccessibilityServiceInfo
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Rect
import android.os.SystemClock
import android.util.Log
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.TextView
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.ActivityTestRule
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.FixMethodOrder
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.MethodSorters
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Pruebas en un teléfono simulado. Gradle recoge las capturas al terminar. */
@RunWith(AndroidJUnit4::class)
@FixMethodOrder(MethodSorters.NAME_ASCENDING)
@Suppress("DEPRECATION")
class PhoneTest {
    @get:Rule val rule = ActivityTestRule(MainActivity::class.java)
    private val test = InstrumentationRegistry.getInstrumentation()
    private val app get() = test.targetContext.applicationContext as App
    private val controller get() = app.controller

    @Before fun permissions() {
        for (name in listOf("RECORD_AUDIO", "POST_NOTIFICATIONS", "CAMERA")) shell("pm grant ${app.packageName} android.permission.$name")
        shell("appops set ${app.packageName} PROJECT_MEDIA allow") // evita la pregunta de Android
    }

    private fun shell(command: String) =
        test.uiAutomation.executeShellCommand(command).use { android.os.ParcelFileDescriptor.AutoCloseInputStream(it).readBytes() }

    private var opened: android.app.Activity? = null // la cámara, cuando está abierta
    private val screen get() = opened ?: rule.activity

    private fun ui(action: () -> Unit) = test.runOnMainSync(action)
    private fun press(text: String) {
        lateinit var found: TextView
        ui { found = find(screen.window.decorView, text) ?: error("No está «$text»"); found.performClick() }
        SystemClock.sleep(400)
    }

    private fun find(view: android.view.View, text: String): TextView? = when {
        view is TextView && view.text.toString().trim() == text && view.isShown -> view
        view is android.view.ViewGroup -> (0 until view.childCount).firstNotNullOfOrNull { find(view.getChildAt(it), text) }
        else -> null
    }

    private fun picture(name: String) {
        SystemClock.sleep(900)
        val folder = InstrumentationRegistry.getArguments().getString("additionalTestOutputDir")?.let(::File)
            ?: File(app.getExternalFilesDir(null), "capturas")
        folder.mkdirs()
        val full = test.uiAutomation.takeScreenshot()
        val scale = 0.5f
        val shot = Bitmap.createScaledBitmap(full, (full.width * scale).toInt(), (full.height * scale).toInt(), true)
        File(folder, "$name.jpg").outputStream().use { shot.compress(Bitmap.CompressFormat.JPEG, 80, it) }
    }

    private fun waitFor(seconds: Int, what: String, ready: () -> Boolean) {
        val limit = SystemClock.elapsedRealtime() + seconds * 1000
        while (SystemClock.elapsedRealtime() < limit) {
            var ok = false
            ui { ok = ready() }
            if (ok) return
            SystemClock.sleep(200)
        }
        throw AssertionError("$what · estado: ${controller.status} · frases: ${controller.finals} · escrito: «${controller.input}» → «${controller.written}»")
    }

    private fun sample(vararg rows: Subtitle) = ui { rows.forEach(controller::onSubtitle) }

    private fun clean() = ui {
        controller.shutdown()
        controller.eraseWritten()
        controller.settings.direction = ""
        controller.chooseMode(Mode.MICROPHONE)
        controller.finals.clear()
        controller.settings.conversation = false
        controller.settings.system = false
        controller.settings.language = "es"
        controller.ui?.showDevices()
        controller.ui?.showSubtitles()
    }

    @Test fun a_pictures() {
        clean()
        whole()
        picture("1-inicio")
        sample(
            Subtitle(1, "Good morning. Thanks for joining the call.", "Buenos días. Gracias por unirse a la llamada.", true, 1.1, "en"),
            Subtitle(2, "Today we are going to talk about the new schedule.", "Hoy vamos a hablar del nuevo horario.", true, 1.2, "en"),
            Subtitle(3, "It starts next week, so", "Empieza la próxima semana, así que", false, 1.0, "en"),
        )
        picture("2-traduciendo")
        ui { rule.activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE }
        SystemClock.sleep(1500)
        turned(wide = true)
        whole()
        picture("3-horizontal")
        press("Conversación")
        turned(wide = true)
        whole()
        picture("14-horizontal-conversacion")
        press("Micrófono")
        ui { rule.activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT }
        SystemClock.sleep(1500)
        turned(wide = false)
        press("Conversación")
        ui { controller.finals.clear() }
        sample(
            Subtitle(1, "Good morning. How can I help you?", "Buenos días. ¿Cómo puedo ayudarle?", true, 1.1, "en"),
            Subtitle(2, "I want to change my appointment to Monday.", "Quiero cambiar mi cita para el lunes.", true, 1.2, "es"),
            Subtitle(3, "Sure, what time works for you", "Claro, ¿a qué hora le viene bien?", false, 1.0, "en"),
        )
        picture("4-conversacion")
        press("Opciones")
        picture("5-opciones")
        shell("input keyevent KEYCODE_BACK")
        press("Abrir la pantalla cara a cara")
        picture("10-cara-a-cara")
        press("Salir")
        press("Micrófono")
        for (i in 4..20) sample(Subtitle(i, "Sentence number $i.", "Frase número $i.", true, 1.0, "en"))
        picture("6-muchas")
        press("Ocultar ajustes")
        picture("7-sin-controles")
        press("Mostrar ajustes")

        // En un teléfono estrecho tampoco se puede cortar ninguna palabra.
        try {
            shell("wm size 840x1870")
            SystemClock.sleep(2500)
            turned(wide = false)
            whole()
            picture("15-estrecho")
            press("Conversación")
            whole()
            picture("16-estrecho-conversacion")
        } finally {
            shell("wm size reset")
            SystemClock.sleep(2500)
        }
        clean()
    }

    /** Ningún texto de la pantalla sale cortado, salvo las frases y lo que se escribe, que se desplazan. */
    private fun whole() = ui {
        fun check(view: android.view.View) {
            if (view is TextView && view !is android.widget.EditText && view.isShown && view.layout != null) {
                val text = view.layout
                val wide = (0 until text.lineCount).maxOf { text.getLineMax(it) } + view.compoundPaddingLeft + view.compoundPaddingRight
                assertTrue("«${view.text}» sale recortado", (0 until text.lineCount).all { text.getEllipsisCount(it) == 0 })
                val high = text.height + view.compoundPaddingTop + view.compoundPaddingBottom
                assertTrue("«${view.text}» sale cortado: $wide de ${view.width} y $high de ${view.height}",
                    wide <= view.width + 2 && high <= view.height + 2)
                val row = view.parent
                if (row is android.widget.LinearLayout) assertTrue("«${view.text}» se sale por abajo: ${view.bottom} de ${row.height}", view.bottom <= row.height + 2)
            }
            if (view is android.view.ViewGroup && view !is android.widget.ScrollView) (0 until view.childCount).forEach { check(view.getChildAt(it)) }
        }
        check(screen.window.decorView)
    }

    /** Espera a que la app se vea entera tras girar: el teléfono simulado a veces tarda y la pantalla sale negra. */
    private fun turned(wide: Boolean, button: String = "Iniciar") {
        val limit = SystemClock.elapsedRealtime() + 20_000
        while (SystemClock.elapsedRealtime() < limit) {
            val shot = test.uiAutomation.takeScreenshot()?.copy(Bitmap.Config.ARGB_8888, false)
            if (shot != null && (shot.width > shot.height) == wide && onScreen(button) != null) {
                // El botón es naranja: si ahí se ve negro, la pantalla no se ha dibujado.
                val at = Rect().also(onScreen(button)!!::getBoundsInScreen)
                val color = shot.getPixel(at.left + 40, at.centerY())
                if (android.graphics.Color.red(color) > 150) return
            }
            SystemClock.sleep(300)
        }
        throw AssertionError("La pantalla no se ve después de girar")
    }

    /** Descarga los modelos de verdad y traduce una voz sintética, frase a frase. */
    @Test fun b_engineTranslatesSpeech() {
        for ((heard, spoken) in listOf(listOf("es", "en") to listOf("en", "es"), listOf("es") to listOf("es"))) hear(heard, spoken)
    }

    private fun hear(heard: List<String>, spoken: List<String>) {
        val events = java.util.Collections.synchronizedList(mutableListOf<Subtitle>())
        val ready = CountDownLatch(1)
        var problem = ""
        val engine = Engine(app.noBackupFilesDir, heard, object : Engine.Listener {
            override fun onStatus(message: String, error: Boolean) { if (error) { problem = message; ready.countDown() } }
            override fun onReady() = ready.countDown()
            override fun onSubtitle(subtitle: Subtitle) { events += subtitle }
        })
        engine.start()
        assertTrue("Los modelos no cargaron", ready.await(600, TimeUnit.SECONDS))
        assertTrue(problem, problem.isEmpty())
        for ((language, text) in listOf(
            "en" to "Good morning everyone. The meeting starts at nine, and my brother is waiting outside.",
            "es" to "Quiero cambiar mi cita para el lunes por la mañana.",
        ).filter { it.first in spoken }.sortedBy { spoken.indexOf(it.first) }) {
            val done = CountDownLatch(1)
            var sound = ShortArray(0)
            var rate = 0
            val voice = Voice(app, { samples, r, _ -> sound = samples; rate = r; done.countDown() }, { message, _ -> Log.i(TAG, message); done.countDown() })
            voice.say(text, language, 1)
            done.await(60, TimeUnit.SECONDS)
            voice.close()
            Log.i(TAG, "voz $language: ${if (rate > 0) sound.size.toFloat() / rate else 0f} s")
            if (sound.isEmpty()) { assertTrue("No hay voz en inglés", language != "en"); continue }
            events.clear()
            val audio = FloatArray((sound.size.toLong() * RATE / rate).toInt()) { sound[(it.toLong() * rate / RATE).toInt()] / 32768f } +
                FloatArray(2 * RATE)
            for (at in audio.indices step RATE / 10) {
                engine.push(audio.copyOfRange(at, minOf(audio.size, at + RATE / 10)))
                SystemClock.sleep(100)
            }
            // El teléfono simulado a veces va muy lento: se espera a la última frase, no un tiempo fijo.
            val (words, translation) = if (language == "en") listOf("hermano", "nueve") to Subtitle::spanish
                else listOf("appointment", "monday") to Subtitle::english
            fun whole() = synchronized(events) { events.filter { it.final } }.joinToString(" ", transform = translation).lowercase()
            val limit = SystemClock.elapsedRealtime() + 40_000
            while (SystemClock.elapsedRealtime() < limit && !words.all { it in whole() }) SystemClock.sleep(200)
            events.toList().forEach { Log.i(TAG, "%s %s %.1f s | %s | %s".format(it.source, if (it.final) "FINAL" else "·", it.latency, it.english, it.spanish)) }
            val finals = events.toList().filter { it.final }
            assertTrue("Idioma equivocado: $finals", finals.isNotEmpty() && finals.all { it.source == language })
            assertTrue("$finals", words.all { it in whole() })
        }
        engine.close()
    }

    /** Micrófono: iniciar, pausar y ventanita flotante, pulsando los botones. */
    @Test fun c_microphoneAndFloatingWindow() {
        clean()
        press("Iniciar")
        waitFor(600, "No empezó a escuchar") { controller.running && controller.status.startsWith("Escuchando") }
        press("Pausar")
        waitFor(10, "No pausó") { !controller.running && controller.status == "En pausa." }
        press("Iniciar")
        waitFor(60, "No volvió a escuchar") { controller.status.startsWith("Escuchando") }
        sample(Subtitle(900, "This floats over your videos.", "Esto flota encima de tus vídeos.", true, 1.0, "en"))
        shell("input keyevent KEYCODE_HOME")
        SystemClock.sleep(6000)
        var floating = false
        ui { floating = rule.activity.isInPictureInPictureMode }
        picture("8-flotante")
        assertTrue("No quedó flotando", floating)
        assertTrue(controller.running)

        // Al cerrar la ventanita, el micrófono no puede quedar abierto.
        val at = rule.activity.windowManager.currentWindowMetrics.bounds
        shell("input tap ${at.centerX()} ${at.centerY()}")
        tapOnScreen("Close", "Cerrar")
        waitFor(15, "Siguió escuchando al cerrar la ventanita") { !controller.running }
        clean()
    }

    /** Busca en todas las ventanas de Android, también en las que no son de la app. */
    private fun onScreen(vararg names: String): AccessibilityNodeInfo? {
        fun look(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? = when {
            node == null -> null
            // Android puede escribir los botones en mayúsculas.
            names.any { it.equals(node.text?.toString(), true) || it.equals(node.contentDescription?.toString(), true) } -> node
            else -> (0 until node.childCount).firstNotNullOfOrNull { look(node.getChild(it)) }
        }
        val automation = test.uiAutomation
        automation.serviceInfo = automation.serviceInfo.apply { flags = flags or AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS }
        return automation.windows.firstNotNullOfOrNull { look(it.root) }
    }

    private fun texts(node: AccessibilityNodeInfo): List<String> = listOfNotNull(node.text?.toString()) +
        (0 until node.childCount).mapNotNull(node::getChild).flatMap(::texts)

    private fun tapOnScreen(vararg names: String) {
        val limit = SystemClock.elapsedRealtime() + 10_000
        while (SystemClock.elapsedRealtime() < limit) {
            val node = onScreen(*names)
            if (node != null) {
                val at = Rect().also(node::getBoundsInScreen)
                shell("input tap ${at.centerX()} ${at.centerY()}")
                return
            }
            SystemClock.sleep(150)
        }
        val seen = test.uiAutomation.windows.mapNotNull { it.root }.flatMap(::texts)
        throw AssertionError("No aparece ${names.toList()}. Se ve: $seen")
    }

    /** Los cambios de la auditoría que no necesitan otra app. */
    @Test fun e_auditChanges() {
        clean()
        // Se quitan los audífonos: pausa, para que la voz no salga por el altavoz.
        press("Iniciar")
        waitFor(60, "No empezó") { controller.status.startsWith("Escuchando") }
        ui { controller.onDevicesChanged(false) }
        assertTrue("Pausó sin motivo", controller.running)
        ui { controller.onDevicesChanged(true) }
        assertTrue("No pausó al quitar los audífonos", !controller.running && "audífonos" in controller.status)

        // Con datos móviles se pregunta antes de descargar lo que falta para conversar.
        val piece = File(app.noBackupFilesDir, "voz-es/tokens.txt")
        val aside = File(app.noBackupFilesDir, "aparte.txt")
        assertTrue(piece.renameTo(aside))
        shell("svc wifi disable")
        SystemClock.sleep(5000)
        try {
            press("Iniciar")
            waitFor(60, "No volvió a empezar") { controller.status.startsWith("Escuchando") }
            press("Conversación")
            SystemClock.sleep(1000)
            assertTrue("Descargó sin preguntar", !controller.running && !piece.exists())
            tapOnScreen("Esperar al wifi")
        } finally {
            aside.renameTo(piece)
            shell("svc wifi enable")
        }
        clean()

        // Voces: se pueden elegir y se oye una muestra.
        val voices = controller.voices("es")
        Log.i(TAG, "voces es: ${voices.values}")
        assertTrue("No hay voces en español", voices.isNotEmpty())
        press("Opciones")
        tapOnScreen("Elegir la voz en español")
        SystemClock.sleep(1000)
        tapOnScreen(voices.values.last())
        waitFor(20, "La voz elegida no sonó") { controller.isSpeaking("es") }
        assertTrue(controller.settings.voice("es") == voices.keys.last())
        picture("11-voces")
        tapOnScreen("Listo")
        waitFor(20, "La muestra no terminó") { !controller.isSpeaking("es") }
        ui { controller.settings.setVoice("es", "") }

        // Tocar una frase la repite; mientras habla por el altavoz, avisa de que no escucha.
        press("Iniciar")
        waitFor(60, "No empezó") { controller.status.startsWith("Escuchando") }
        sample(Subtitle(950, "Where is the pharmacy? I have been looking for it.", "¿Dónde está la farmacia? La he estado buscando.", true, 1.0, "en"))
        waitFor(20, "No habló") { controller.isSpeaking("es") }
        waitFor(5, "No avisó de la espera") { controller.waiting }
        SystemClock.sleep(150)
        assertTrue("El aviso no se ve", onScreen("Espera, está hablando la voz.") != null)
        waitFor(20, "No terminó") { !controller.isSpeaking("es") && !controller.waiting }
        tapOnScreen("¿Dónde está la farmacia? La he estado buscando.")
        waitFor(20, "No repitió la frase") { controller.isSpeaking("es") }

        assertTrue("¿Dónde está la farmacia?" in controller.text())
        // Un solo botón para el idioma: al elegir inglés, traduce del español al inglés y habla en inglés.
        press("Oír en español")
        tapOnScreen("Inglés")
        waitFor(60, "No siguió escuchando en inglés") { controller.settings.language == "en" && controller.status.startsWith("Escuchando") }
        sample(Subtitle(951, "I need to see a doctor.", "Necesito ver a un médico.", true, 1.0, "es"))
        waitFor(20, "No habló en inglés") { controller.isSpeaking("en") }
        picture("12-oir-en-ingles")
        press("Conversación")
        picture("13-conversacion-ingles")
        press("Micrófono")
        press("Oír en inglés")
        tapOnScreen("Español")
        waitFor(60, "No volvió al español") { controller.settings.language == "es" && controller.status.startsWith("Escuchando") }

        press("Opciones")
        tapOnScreen("Borrar la conversación")
        tapOnScreen("Borrar")
        waitFor(10, "No borró") { controller.finals.none { it.id == 950 } }
        clean()
    }

    /** Texto escrito: con el teclado de verdad, en los dos sentidos, y se puede oír, copiar y borrar. */
    @Test fun f_writtenText() {
        clean()
        shell("settings put secure show_ime_with_hard_keyboard 1")
        press("Iniciar")
        waitFor(60, "No empezó") { controller.status.startsWith("Escuchando") }
        press("Escribir")
        assertTrue("Siguió escuchando", !controller.running)
        whole()
        picture("17-escribir")
        tapOnScreen("Escribe o pega aquí")
        SystemClock.sleep(3000)
        val insets = rule.activity.window.decorView.rootWindowInsets
        assertTrue("No salió el teclado", insets.isVisible(android.view.WindowInsets.Type.ime()))
        writable()
        shell("input text manana%sno")
        // Conectar un teclado a mitad de una frase no puede cortarla.
        ui { rule.activity.onConfigurationChanged(rule.activity.resources.configuration) }
        shell("input text %spuedo%sir")
        SystemClock.sleep(1000)
        picture("18-escribir-teclado")
        waitFor(20, "No se escribió") { controller.input.lowercase().trim() == "manana no puedo ir" }
        whole()
        // El botón tiene que quedar por encima del teclado.
        val button = Rect().also(onScreen("Traducir")!!::getBoundsInScreen)
        val keyboard = insets.getInsets(android.view.WindowInsets.Type.ime()).bottom
        assertTrue("El teclado tapa «Traducir»", button.bottom <= rule.activity.window.decorView.height - keyboard)
        tapOnScreen("Traducir")
        translated("es", "can't", "tomorrow")
        whole()
        picture("19-escrito")
        press("Oír")
        waitFor(20, "No leyó la traducción") { controller.isSpeaking("en") }
        waitFor(20, "No terminó de leer") { !controller.speaking }
        press("Copiar")

        // Se corrige el idioma a mano, y vuelve a automático.
        press("Automático (español o inglés)")
        tapOnScreen("Español → Inglés")
        waitFor(10, "No cambió la dirección") { controller.settings.direction == "es" }
        translated("es", "tomorrow")
        press("Español → Inglés")
        tapOnScreen("Automático (español o inglés)")
        waitFor(10, "No volvió a automático") { controller.settings.direction == "" }
        translated("es", "tomorrow")

        write("Hello Maria,\n\nCan you call me later? I can't come tomorrow because I'm sick.\nThank you")
        translated("en", "mañana", "gracias")
        assertTrue("Perdió las líneas: ${controller.written}", controller.written.lines().size == 4)
        write("house")
        translated("en", "casa")

        // Con datos móviles se pregunta antes de descargar lo que falta para escribir.
        val piece = File(app.noBackupFilesDir, "es-en").listFiles()!!.first { it.isFile }
        val aside = File(app.noBackupFilesDir, "aparte.txt")
        assertTrue(piece.renameTo(aside))
        shell("svc wifi disable")
        SystemClock.sleep(5000)
        try {
            write("Quiero cambiar mi cita.")
            SystemClock.sleep(1000)
            tapOnScreen("Esperar al wifi")
            assertTrue("Descargó sin preguntar", !piece.exists())
        } finally {
            aside.renameTo(piece)
            shell("svc wifi enable")
        }

        write("Hola María:\n\nMañana no puedo ir a trabajar porque estoy enferma. ¿Podemos cambiar el turno al viernes?\n\nGracias")
        translated("es", "friday", "thank")
        ui { rule.activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE }
        SystemClock.sleep(1500)
        turned(wide = true, "Traducir")
        whole()
        picture("20-escribir-horizontal")
        lateinit var box: Rect
        ui { box = Rect().also(edit(rule.activity.window.decorView)!!::getGlobalVisibleRect) }
        shell("input tap ${box.centerX()} ${box.centerY()}")
        SystemClock.sleep(3000)
        writable()
        shell("input text zz")
        waitFor(20, "No se escribió en horizontal") { "zz" in controller.input }
        picture("22-escribir-horizontal-teclado")
        press("Traducir")
        translated("es", "friday")
        ui { rule.activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT }
        SystemClock.sleep(1500)
        turned(wide = false, "Traducir")
        assertTrue("Girar borró el texto", controller.input.startsWith("Hola") && controller.written.isNotEmpty())
        try {
            shell("wm size 840x1870")
            SystemClock.sleep(2500)
            turned(wide = false, "Traducir")
            whole()
            picture("21-escribir-estrecho")
        } finally {
            shell("wm size reset")
            SystemClock.sleep(2500)
        }
        press("Borrar")
        assertTrue(controller.input.isEmpty() && controller.written.isEmpty())

        // Al volver, el micrófono sigue funcionando.
        press("Micrófono")
        press("Iniciar")
        waitFor(60, "No volvió a escuchar") { controller.status.startsWith("Escuchando") }
        clean()
    }

    private fun edit(view: android.view.View): android.widget.EditText? = view as? android.widget.EditText
        ?: (view as? android.view.ViewGroup)?.let { group -> (0 until group.childCount).firstNotNullOfOrNull { edit(group.getChildAt(it)) } }

    /** Con el teclado abierto, la caja conserva el cursor y se ve. */
    private fun writable() = ui {
        val box = edit(rule.activity.window.decorView)!!
        assertTrue("La caja perdió el cursor al salir el teclado", box.hasFocus())
        assertTrue("La caja no se ve: ${box.height}", box.height >= box.lineHeight)
    }

    /** Cámara de verdad y fotos con texto: un cartel, un menú en español y una hoja torcida. */
    @Test fun g_photos() {
        clean()
        press("Iniciar")
        waitFor(600, "No empezó") { controller.status.startsWith("Escuchando") }
        val monitor = test.addMonitor(CameraActivity::class.java.name, null, false)
        press("Cámara")
        val camera = monitor.waitForActivityWithTimeout(20_000) as? CameraActivity ?: error("No se abrió la cámara")
        opened = camera
        try {
            waitFor(60, "No se abrió la cámara: ${camera.message}") { camera.message.startsWith("Apunta") }
            assertTrue("Siguió escuchando", !controller.running)
            SystemClock.sleep(2500)
            whole()
            picture("23-camara")
            press("Tomar foto")
            waitFor(60, "No tomó la foto") { camera.showingPhoto && !camera.message.startsWith("Leyendo") }
            Log.i(TAG, "foto simulada: ${camera.message}")
            press("Otra foto")
            waitFor(20, "No volvió a la cámara") { !camera.showingPhoto && camera.message.startsWith("Apunta") }

            photo(camera, sheet(1200, 900, Color.rgb(20, 90, 60), Color.WHITE,
                listOf("NO SMOKING" to 110f, "Please keep this door closed" to 60f, "at all times. Thank you." to 60f)), "es", "puerta", "gracias", "fumar")
            assertTrue("Partió la frase: ${camera.translated}", camera.translated.lines().size == 2)
            whole()
            picture("24-foto-cartel")
            press("Ver original")
            press("Ver traducción")
            press("Oír")
            waitFor(20, "No leyó la foto") { controller.isSpeaking("es") }
            press("Parar")
            press("Copiar")

            photo(camera, sheet(1000, 1300, Color.rgb(250, 245, 230), Color.rgb(70, 40, 20),
                listOf("Menú del día" to 90f, "Sopa de pollo" to 55f, "Arroz con frijoles negros" to 55f, "Ensalada verde" to 55f, "Pan y agua" to 55f, "12.50" to 55f)), "en", "chicken", "rice", "salad", "water")
            assertTrue("Mezcló los platos: ${camera.translated}", camera.translated.lines().size == 5)
            val sizes = camera.sizes.drop(1) // sin el título
            Log.i(TAG, "letras del menú: ${camera.sizes}")
            assertTrue("Letra desigual en el menú: $sizes", sizes.max() < sizes.min() * 1.15f)
            picture("25-foto-menu")

            val page = sheet(1100, 800, Color.rgb(235, 235, 235), Color.BLACK, listOf(
                "The office will be closed" to 60f, "tomorrow because of the storm." to 60f, "We will open again on Monday." to 60f))
            photo(camera, Bitmap.createBitmap(page, 0, 0, page.width, page.height, android.graphics.Matrix().apply { postRotate(9f) }, true),
                "es", "oficina", "tormenta", "lunes")
            assertTrue("Partió el párrafo: ${camera.translated}", camera.translated.lines().size == 1)
            picture("26-foto-torcida")

            ui { camera.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE }
            SystemClock.sleep(3000)
            whole()
            picture("27-foto-horizontal")
            ui { camera.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT }
            SystemClock.sleep(3000)
            assertTrue("Girar borró la foto", camera.translated.isNotEmpty())
            shell("wm size 840x1870")
            SystemClock.sleep(2500)
            whole()
            picture("28-foto-estrecho")
            shell("wm size reset")
            SystemClock.sleep(2500)

            ui { camera.read(Bitmap.createBitmap(600, 600, Bitmap.Config.ARGB_8888).apply { eraseColor(Color.WHITE) }) }
            waitFor(30, "No avisó de que no hay texto") { camera.message.startsWith("No encontré texto") }
            press("Salir")
        } finally {
            shell("wm size reset")
            test.removeMonitor(monitor)
            opened = null
            if (!camera.isFinishing) ui { camera.finish() }
        }
        SystemClock.sleep(2000)
        // Al volver, el micrófono sigue funcionando.
        press("Iniciar")
        waitFor(60, "No volvió a escuchar") { controller.status.startsWith("Escuchando") }
        clean()
    }

    private fun photo(camera: CameraActivity, picture: Bitmap, to: String, vararg words: String) {
        ui { camera.read(picture) }
        val end = if (to == "es") "Traducido del inglés al español." else "Traducido del español al inglés."
        try {
            waitFor(90, "No tradujo la foto") { camera.message == end }
        } catch (e: AssertionError) { throw AssertionError("${e.message} · foto: ${camera.message}") }
        Log.i(TAG, "foto | ${camera.translated.replace("\n", " / ")}")
        assertTrue("Falta algo en: ${camera.translated}", words.all { it in camera.translated.lowercase() })
    }

    /** Una hoja con líneas de texto, como si fuera una foto. */
    private fun sheet(width: Int, height: Int, back: Int, ink: Int, lines: List<Pair<String, Float>>): Bitmap {
        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        val canvas = android.graphics.Canvas(bitmap).apply { drawColor(back) }
        val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = ink }
        var y = 160f
        for ((text, size) in lines) { paint.textSize = size; canvas.drawText(text, 80f, y, paint); y += size * 1.7f }
        return bitmap
    }

    private fun write(text: String) {
        ui { controller.input = text; controller.ui!!.showWritten() }
        press("Traducir")
    }

    private fun translated(from: String, vararg words: String) {
        val end = if (from == "es") "Traducido del español al inglés." else "Traducido del inglés al español."
        waitFor(90, "No tradujo bien") {
            controller.status == end && words.all { it in controller.written.lowercase() }
        }
        Log.i(TAG, "escrito | ${controller.input} | ${controller.written}".replace("\n", " / "))
    }

    /** Traduce lo que suena en otra app, como un vídeo de YouTube. */
    @Test fun d_translatesOtherApps() {
        clean()
        press("Vídeos")
        press("Iniciar")
        waitFor(120, "No empezó a escuchar el sistema") { controller.running && controller.status.startsWith("Escuchando") }
        shell("am start -W -n app.pruebasonido/.Sound")
        waitFor(90, "No tradujo la otra app") {
            controller.finals.joinToString(" ") { it.spanish }.lowercase().let { "niños" in it || "jardín" in it || "cenar" in it }
        }
        controller.finals.forEach { Log.i(TAG, "otra app | %.1f s | ${it.english} | ${it.spanish}".format(it.latency)) }
        var spoke = false
        waitFor(20, "La voz no sonó") { spoke = spoke || controller.isSpeaking("es"); spoke }
        picture("9-otra-app")
        // La voz baja el vídeo, y el vídeo bajado se tiene que entender igual de bien.
        val normal = understood(lower = false)
        val lowered = understood(lower = true)
        assertTrue("Con el vídeo bajado entendió $lowered de $PHRASES; sin bajarlo, $normal", lowered >= normal - 1 && lowered >= PHRASES - 2)
        clean()
        shell("am force-stop app.pruebasonido")
    }

    /** Frases enteras y exactas que entiende de otra app, comprobando si Android le baja el volumen. */
    private fun understood(lower: Boolean): Int {
        ui { controller.setLowerVideo(lower); controller.finals.clear() }
        waitFor(30, "No llegó otra frase") { controller.finals.isNotEmpty() }
        ui { controller.finals.clear() } // la primera pudo empezar antes del cambio
        var ducked = false
        waitFor(90, "Tradujo pocas frases") {
            if (!ducked && controller.isSpeaking("es")) ducked = DUCKED.containsMatchIn(String(shell("dumpsys audio")))
            controller.finals.size >= PHRASES
        }
        val heard = controller.finals.toList().take(PHRASES)
        heard.forEach { Log.i(TAG, "bajado=$lower | ${it.english} | ${it.spanish}") }
        assertTrue("Bajar el vídeo: se pidió $lower y pasó $ducked", ducked == lower)
        val right = heard.count { it.english.trimEnd('.') in SAID }
        Log.i(TAG, "bajado=$lower | bien $right de $PHRASES")
        return right
    }

    private companion object {
        const val TAG = "PRUEBA"
        const val PHRASES = 10
        val SAID = listOf("The children are playing in the garden", "We are going to have dinner at eight")
        val DUCKED = Regex("ducked players piids:\\s*uid:\\d+ piids: \\d") // así lo escribe Android
    }
}
