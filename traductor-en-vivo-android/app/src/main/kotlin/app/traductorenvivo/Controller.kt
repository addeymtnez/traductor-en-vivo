package app.traductorenvivo

import android.content.Context
import android.media.projection.MediaProjection
import android.os.Handler
import android.os.Looper
import android.os.SystemClock

/** Qué se traduce. */
enum class Mode(val title: String, val icon: Int) {
    MICROPHONE("Micrófono", R.drawable.ic_mic),
    VIDEOS("Vídeos", R.drawable.ic_video),
    CONVERSATION("Conversación", R.drawable.ic_talk),
    WRITE("Escribir", R.drawable.ic_write),
}

/** El estado de la app. Vive aunque se cierre la pantalla. Todo ocurre en el hilo principal, salvo [onAudio]. */
class Controller(private val context: Context) : Engine.Listener, Writer.Listener {
    interface Ui {
        fun showState()
        fun showSubtitles()
        fun showDevices()
        fun showWritten()
    }

    val settings = Settings(context)
    val devices = Devices(context)
    val finals = ArrayDeque<Subtitle>()
    var partial: Subtitle? = null
        private set
    var running = false
        private set
    var status = "Pulsa Iniciar."
        private set
    var isError = false
        private set
    var ui: Ui? = null
    var onState: () -> Unit = {} // avisa al servicio para que actualice la notificación

    private val main = Handler(Looper.getMainLooper())
    private val quieter = Quieter(context)
    private val player = Player(devices, { on -> if (!on || (projection != null && settings.lowerVideo)) quieter.set(on) }) {
        main.post { notice(it) }
    }
    private val voice = Voice(context, ::onVoice, { message, language ->
        main.post {
            if (language == settings.language) settings.output = null
            ui?.showDevices()
            notice(message)
        }
    }, settings::voice)
    private val transcript = Transcript(context)
    private val pace = Pace()
    private var engine: Engine? = null
    private var engineHears = emptyList<String>() // idiomas que entiende el motor actual
    private var listener: Listener? = null
    @Volatile private var projection: MediaProjection? = null
    private var noticeUntil = 0L
    private var silentSince = 0L
    @Volatile private var hears = false // copia de [running] para el hilo del sonido
    @Volatile private var level = 0f

    /** Ahora no se escucha, para no traducir la propia voz de la app. */
    @Volatile var waiting = false
        private set

    var input = "" // lo que se está escribiendo
    var written = "" // su traducción
        private set
    private var writtenFrom = "es"
    private var writeTurn = 0
    private var writer: Writer? = null
    private var photo = false // está abierta la cámara

    init {
        devices.watch { gone -> main.post { onDevicesChanged(gone) } }
        status = ready
    }

    val mode get() = if (settings.writing) Mode.WRITE else if (settings.conversation) Mode.CONVERSATION else if (settings.system) Mode.VIDEOS else Mode.MICROPHONE
    val usesSystem get() = mode == Mode.VIDEOS
    val needsProjection get() = usesSystem && projection == null
    val download get() = Models.missing(context.noBackupFilesDir,
        if (settings.writing) Models.writing(writingFrom(input)) else Models.listening(heard))

    /** Idiomas que se van a hablar: en una conversación, los dos; si no, el contrario del que quieres oír. */
    private val heard get() = if (settings.conversation) listOf("es", "en") else listOf(other(settings.language))
    private val ready get() = when {
        settings.writing -> WRITE_HELP
        needsProjection -> "Pulsa Iniciar y permite compartir el sonido."
        settings.conversation -> "Pulsa Iniciar y hablen por turnos."
        settings.language == "es" -> "Pulsa Iniciar para traducir del inglés al español."
        else -> "Pulsa Iniciar para traducir del español al inglés."
    }

    /** Por dónde se dice cada idioma. En una conversación, la otra persona oye el suyo por el altavoz del teléfono. */
    private fun outputFor(language: String): String? {
        if (settings.writing || photo) return settings.output ?: "" // aquí la voz solo suena si pulsas «Oír»
        val mine = settings.output ?: return null
        if (!settings.conversation || language == settings.language) return mine
        return devices.speakers().keys.firstOrNull { it == Devices.PHONE_SPEAKER } ?: mine
    }

    val speaking get() = player.speaking
    fun takeLevel(): Float = level.also { level = 0f }
    fun isSpeaking(language: String) = player.speaking && player.language == language

    // --- escuchar y pausar ---

    /** [shared]: permiso recién concedido para oír lo que suena en el teléfono. */
    fun start(shared: MediaProjection? = null) {
        if (shared != null) {
            releaseCapture()
            projection = shared
            shared.registerCallback(object : MediaProjection.Callback() {
                override fun onStop() {
                    if (projection !== shared) return
                    projection = null
                    listener?.stop()
                    listener = null
                    if (running) stop("Android dejó de compartir el sonido. Pasa también al bloquear la pantalla. Pulsa Iniciar para seguir.", true)
                }
            }, main)
        }
        if (running || settings.writing) return
        if (!usesSystem) releaseCapture()
        if (needsProjection) {
            show("Abre la app y pulsa Iniciar para compartir el sonido.", true)
            return changed()
        }
        if (listener == null && !listen()) return
        if (engine?.closed != false || engineHears != heard) {
            engine?.close()
            engineHears = heard
            engine = Engine(context.noBackupFilesDir, engineHears, Guard(this))
        }
        running = true
        hears = true
        silentSince = SystemClock.elapsedRealtime()
        engine?.start()
        changed()
    }

    private fun listen(): Boolean {
        val microphone = devices.microphones()[settings.microphone]
        return try {
            listener = Listener(microphone, projection, ::onAudio) { main.post { onLost() } }
            true
        } catch (e: Exception) {
            val system = projection != null
            releaseCapture() // la próxima vez se pide el permiso de nuevo
            show("No se pudo escuchar (${e.message}). " + (if (system) "Pulsa Iniciar otra vez."
                else "Cierra otras apps que usen el micrófono y prueba otra vez."), true)
            changed()
            false
        }
    }

    fun stop(message: String = "En pausa.", error: Boolean = false) {
        running = false
        hears = false
        waiting = false
        if (engine?.ready == false) { // pausar también detiene la descarga; luego sigue donde iba
            engine?.close()
            engine = null
        }
        // Al pausar se conserva el permiso de captura: Android lo pediría de nuevo cada vez.
        if (projection == null) { listener?.stop(); listener = null }
        engine?.flush()
        quiet()
        show(message, error)
        changed()
    }

    /** Cierra del todo: suelta el micrófono, la captura y los modelos. */
    fun shutdown() {
        if (running) stop()
        keepPartial()
        releaseCapture()
        engine?.close()
        engine = null
        if (!isError) show(ready)
        quieter.set(false)
        changed()
    }

    private fun releaseCapture() {
        listener?.stop()
        listener = null
        val old = projection
        projection = null // antes de parar, para que no parezca un corte
        old?.stop()
    }

    private fun onLost() {
        if (!running) return
        listener = null
        if (!listen()) stop("Se perdió el sonido. Pulsa Iniciar para volver a escuchar.", true)
    }

    /** Llega desde el hilo del sonido. */
    private fun onAudio(samples: FloatArray) {
        if (!hears) return
        val loud = peak(samples)
        val echo = projection == null && settings.muteWhileSpeaking && player.speaking && !Devices.isPrivate(player.device)
        waiting = echo
        if (!echo) level = maxOf(level, loud)
        engine?.push(if (echo) FloatArray(samples.size) else samples)
        if (loud > 0) silentSince = SystemClock.elapsedRealtime()
        else if (projection != null && SystemClock.elapsedRealtime() - silentSince > 12_000) {
            silentSince = Long.MAX_VALUE / 2 // se avisa una vez por silencio
            main.post { notice("No llega sonido. Pon el vídeo a sonar. Algunas apps, como Netflix, no permiten escucharlas.") }
        }
    }

    // --- ajustes ---

    private fun change(action: () -> Unit) {
        val wasRunning = running
        if (wasRunning) stop()
        keepPartial()
        action()
        ui?.showDevices()
        changed()
        // Si falta descargar algo, la pantalla pregunta antes de gastar datos.
        if (wasRunning && !needsProjection && download == 0L) ListenService.start(context, null) // así Android sabe qué se escucha ahora
        else if (!running) show(ready)
    }

    fun chooseMode(chosen: Mode) {
        if (chosen == mode) return
        if (chosen == Mode.WRITE) {
            ListenService.close(context)
            shutdown() // suelta el micrófono y la memoria
        } else if (settings.writing) {
            quiet()
            writeTurn = -1
            writer?.close()
            writer = null
        }
        change {
            settings.writing = chosen == Mode.WRITE
            settings.conversation = chosen == Mode.CONVERSATION
            settings.system = chosen == Mode.VIDEOS
        }
    }
    fun chooseLanguage(language: String) { if (language != settings.language) change { settings.language = language } }
    fun chooseMicrophone(name: String) = if (usesSystem) settings.microphone = name else change { settings.microphone = name }

    fun chooseOutput(output: String?) {
        quiet()
        settings.output = output
        ui?.showDevices()
    }

    /** Voces del teléfono para elegir: nombre interno → nombre claro. */
    fun voices(language: String): Map<String, String> = voice.available(language)

    fun chooseVoice(language: String, name: String) {
        settings.setVoice(language, name)
        testVoice(language) // para oírla al momento
    }

    fun testVoice(language: String) {
        val output = outputFor(language) ?: return
        quiet()
        show("Probando la voz por «${output.ifEmpty { "la salida de Android" }}». Si no la oyes, sube el volumen o elige otra.")
        val text = if (language == "es") "Hola. Por aquí vas a oír la traducción." else "Hello. You will hear the translation here."
        voice.say(text, language, settings.voiceSpeed)
    }

    fun resizeFont(delta: Int) {
        settings.fontSize = (settings.fontSize + delta).coerceIn(14, 60)
        ui?.showSubtitles()
        ui?.showWritten()
    }

    fun onDevicesChanged(headphonesGone: Boolean) {
        ui?.showDevices()
        // Con una salida elegida a mano, Player avisa y calla. Con «Predeterminada», Android pasaría la voz al altavoz.
        if (headphonesGone && running && settings.output == "") {
            stop("Se desconectaron los audífonos. Pausé para que nadie más oiga la voz. Pulsa Iniciar para seguir.", true)
        }
    }

    fun setLowerVideo(on: Boolean) {
        settings.lowerVideo = on
        if (!on) quieter.set(false) // sin esperar a que la voz termine
    }

    // --- texto escrito ---

    /** Idioma del texto: el elegido o, en automático, el que se reconoce. */
    private fun writingFrom(text: String): String {
        val score = Language.score(text)
        return settings.direction.ifEmpty { if (score > 0) "es" else if (score < 0) "en" else settings.language }
    }

    fun translateInput() {
        val text = input.trim()
        if (text.isEmpty()) return show(WRITE_HELP)
        if (text.length > MAX_LETTERS) return show("El texto es muy largo. Traduce hasta $MAX_LETTERS letras cada vez.", true)
        quiet()
        written = ""
        ui?.showWritten()
        show("Preparando el traductor…")
        val current = writer ?: Writer(context.noBackupFilesDir, this).also { writer = it }
        writeTurn = current.translate(text, settings.direction.ifEmpty { null }, settings.language)
    }

    override fun onWriting(message: String, error: Boolean) {
        main.post { if (settings.writing && writeTurn > 0) show(message, error) }
    }

    override fun onWritten(turn: Int, text: String, source: String, done: Boolean) {
        main.post {
            if (turn != writeTurn) return@post
            written = text
            writtenFrom = source
            if (done) show(if (source == "es") "Traducido del español al inglés." else "Traducido del inglés al español.")
            ui?.showWritten()
        }
    }

    fun eraseWritten() {
        writer?.cancel()
        writeTurn = -1
        quiet()
        input = ""
        written = ""
        show(ready)
        ui?.showWritten()
    }

    fun sayWritten() = say(written, other(writtenFrom))

    /** Lee un texto en voz alta; si ya está hablando, calla. */
    fun say(text: String, language: String) {
        if (player.speaking) return quiet()
        voice.say(text.take(MAX_SAID), language, settings.voiceSpeed)
    }

    // --- cámara ---

    /** Al abrir la cámara se deja de escuchar y se suelta la memoria. */
    fun openPhoto() {
        ListenService.close(context)
        shutdown()
        quiet()
        writeTurn = -1
        writer?.close()
        writer = null
        photo = true
    }

    fun closePhoto() {
        quiet()
        photo = false
    }

    // --- lo ya traducido ---

    /** Dice otra vez una frase. */
    fun repeat(subtitle: Subtitle) {
        val target = other(subtitle.source)
        if (settings.output == null) return notice("Elige una salida para oír la voz.")
        voice.say(if (target == "es") subtitle.spanish else subtitle.english, target, settings.voiceSpeed)
    }

    fun clear() {
        finals.clear()
        partial = null
        transcript.next()
        ui?.showSubtitles()
    }

    /** Todo lo que se ve, para copiar o compartir. */
    fun text(): String = finals.joinToString("\n\n") { it.text() }

    // --- avisos del motor y de la voz ---

    fun quiet() {
        voice.silence()
        player.stop()
    }

    private fun onVoice(samples: ShortArray, rate: Int, language: String) {
        outputFor(language)?.let { player.play(samples, rate, it, language) }
    }

    /** Los avisos de un motor ya reemplazado se ignoran. */
    private inner class Guard(private val target: Engine.Listener) : Engine.Listener {
        private val mine get() = engine?.let { current -> current.listener === this } ?: false
        override fun onStatus(message: String, error: Boolean) { main.post { if (mine) target.onStatus(message, error) } }
        override fun onReady() { main.post { if (mine) target.onReady() } }
        override fun onSubtitle(subtitle: Subtitle) { main.post { if (mine) target.onSubtitle(subtitle) } }
    }

    override fun onStatus(message: String, error: Boolean) {
        if (error && running && engine?.ready != true) stop(message, true)
        else if (error) notice(message)
        else if (running) show(message)
    }

    override fun onReady() { if (running) show("Escuchando…") }

    override fun onSubtitle(subtitle: Subtitle) {
        if (subtitle.final) {
            add(subtitle)
            val target = other(subtitle.source)
            if (running && settings.output != null) {
                val text = if (target == "es") subtitle.spanish else subtitle.english
                voice.say(text, target, pace.next(settings.voiceSpeed, player.behind))
            }
        } else {
            partial = subtitle
        }
        if (running && SystemClock.elapsedRealtime() > noticeUntil) {
            show("Escuchando · retraso %.1f s".format(subtitle.latency))
        }
        ui?.showSubtitles()
    }

    private fun add(subtitle: Subtitle) {
        finals += subtitle
        while (finals.size > HISTORY) finals.removeFirst()
        partial = null
        if (!settings.keepTranscript) return
        try {
            transcript.add(subtitle)
        } catch (e: Exception) {
            settings.keepTranscript = false
            notice("No se pudo guardar la conversación (${e.message}).")
        }
    }

    /** Conserva la última frase si el motor se cierra antes de terminarla. */
    private fun keepPartial() {
        partial?.let { add(it) }
        ui?.showSubtitles()
    }

    /** Aviso que se mantiene unos segundos aunque siga la traducción. */
    fun notice(message: String) {
        noticeUntil = SystemClock.elapsedRealtime() + 10_000
        show(message, true)
    }

    private fun show(message: String, error: Boolean = false) {
        status = message
        isError = error
        ui?.showState()
    }

    private fun changed() {
        ui?.showState()
        onState()
    }

    private companion object {
        const val HISTORY = 200
        const val MAX_LETTERS = 5000
        const val MAX_SAID = 3900 // Android no dice textos más largos
        const val WRITE_HELP = "Escribe o pega un texto y pulsa Traducir."
        fun other(language: String) = if (language == "es") "en" else "es"
    }
}
