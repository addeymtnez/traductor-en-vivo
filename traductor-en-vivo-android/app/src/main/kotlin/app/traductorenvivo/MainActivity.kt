package app.traductorenvivo

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.PictureInPictureParams
import android.app.RemoteAction
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.Icon
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.DocumentsContract
import android.text.Editable
import android.text.InputType
import android.text.TextUtils
import android.text.TextWatcher
import android.util.Rational
import android.view.Gravity
import android.view.Menu
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowInsets
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/** La misma ventana de Windows, adaptada al teléfono. */
class MainActivity : Activity(), Controller.Ui {
    private val controller get() = (application as App).controller
    private val settings get() = controller.settings

    private lateinit var header: View
    private lateinit var controls: LinearLayout
    private lateinit var footer: View
    private lateinit var toolbar: View
    private lateinit var modes: Map<Mode, TextView>
    private lateinit var cameraButton: TextView
    private lateinit var modeHint: TextView
    private lateinit var controlsButton: TextView
    private lateinit var heard: LevelBar
    private lateinit var spoken: LevelBar
    private lateinit var languageBox: DeviceBox
    private lateinit var outputBox: DeviceBox
    private lateinit var testButton: TextView
    private lateinit var subtitles: View
    private lateinit var writing: View
    private lateinit var outputCard: View
    private lateinit var input: EditText
    private lateinit var result: TextView
    private lateinit var sayButton: TextView
    private lateinit var resultButtons: List<TextView>
    private val voiceSettings = mutableListOf<View>() // no hacen falta al escribir
    private var typing = false // el teclado está abierto
    private lateinit var scroll: ScrollView
    private lateinit var list: LinearLayout
    private lateinit var latest: TextView
    private lateinit var start: TextView
    private lateinit var status: TextView
    private lateinit var face: FaceView
    private lateinit var faceButton: TextView
    private var wide = false // en horizontal
    private var built = 0 to 0 // tamaño para el que se construyó la pantalla
    private val tight get() = built.first < 380 // teléfono estrecho
    private var hidden = false // controles ocultos
    private var following = true // se ve lo último, salvo que subas a releer
    private var small = false // ventanita flotante
    private var facing = false // cara a cara
    private var visible = false
    private var waiting = false // se está mostrando el aviso de espera
    private var leftFloating = false // acaba de dejar de flotar: falta saber si se abrió o se cerró

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        build()
        window.decorView.setOnApplyWindowInsetsListener { view, insets ->
            @Suppress("DEPRECATION")
            val open = if (Build.VERSION.SDK_INT >= 30) insets.isVisible(WindowInsets.Type.ime())
                else insets.systemWindowInsetBottom > dp(120)
            // Al momento, no después: si la caja se queda sin altura, Android le quita el cursor y no se puede escribir.
            if (open != typing) { typing = open; arrange() }
            view.onApplyWindowInsets(insets)
        }
    }

    override fun onStart() {
        super.onStart()
        visible = true
        controller.ui = this
        refresh()
        header.post(object : Runnable {
            override fun run() {
                if (controller.ui !== this@MainActivity) return
                updateLevels()
                header.postDelayed(this, 60)
            }
        })
    }

    override fun onStop() {
        if (controller.ui === this) controller.ui = null
        visible = false
        if (leftFloating) closeAll()
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        leftFloating = false
    }

    /** Deja de escuchar y suelta todo. */
    private fun closeAll() {
        leftFloating = false
        ListenService.close(this)
        controller.shutdown()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        @Suppress("DEPRECATION")
        if (facing) face(false) else super.onBackPressed()
    }

    private fun refresh() {
        showDevices()
        showState()
        showSubtitles()
        showWritten()
    }

    // --- construcción ---

    private fun build() {
        built = size(resources.configuration)
        wide = built.first >= 600
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.WHITE) }
        toolbar = buildToolbar()
        header = buildHeader()
        root.addView(header, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), 0, dp(14), 0)
        }
        controls = buildControls()
        body.addView(controls, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(12) })
        if (!wide) body.addView(toolbar, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(4) })
        subtitles = buildSubtitles()
        body.addView(subtitles, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f).apply { topMargin = dp(4) })
        writing = buildWriting()
        body.addView(writing, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f).apply { topMargin = dp(8) })
        footer = buildFooter()
        body.addView(footer, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        root.addView(body, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        face = FaceView(this, ::toggle) { face(false) }
        setContentView(FrameLayout(this).apply { addView(root); addView(face) })
        arrange()
    }

    private fun buildHeader(): View {
        val options = button("Opciones", 15f) {}.apply {
            setOnClickListener { showOptions(it) }
            setTextColor(Color.WHITE)
            icon(R.drawable.ic_options, Color.WHITE)
            background = Look.touchable(context, null, light = true)
            setPadding(dp(12), 0, dp(12), 0)
        }
        return LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Look.HEADER)
            setPadding(dp(16), dp(4), dp(4), dp(4))
            addView(label("Traductor en vivo", 19f, Color.WHITE, bold = true), LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            if (wide) addView(toolbar)
            addView(options, LinearLayout.LayoutParams(WRAP_CONTENT, dp(48)))
        }
    }

    /** Un icono pequeño delante del texto. */
    private fun TextView.icon(image: Int, color: Int) {
        val drawing = getDrawable(image)!!.mutate().apply { setTint(color); setBounds(0, 0, dp(20), dp(20)) }
        setCompoundDrawablesRelative(drawing, null, null, null)
        compoundDrawablePadding = dp(6)
    }

    /** Tamaño de la letra y esconder los ajustes. Va justo encima del texto o, en horizontal, en la barra naranja. */
    private fun buildToolbar(): View {
        val color = if (wide) Color.WHITE else Look.DARK
        controlsButton = button("", 14f) { hidden = !hidden; arrange() }.apply {
            setTextColor(color)
            background = Look.touchable(context, null, light = wide)
            setPadding(dp(4), 0, dp(10), 0)
        }
        fun size(text: String, about: String, delta: Int) = button(text, 17f) { controller.resizeFont(delta) }.apply {
            contentDescription = about
            setTextColor(color)
            background = Look.touchable(context, if (wide) null else Look.box(context, Color.WHITE, Look.LINE, 8), light = wide)
            setPadding(0, 0, 0, 0)
        }
        return LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(controlsButton, LinearLayout.LayoutParams(WRAP_CONTENT, dp(44)))
            if (!wide) addView(View(context), LinearLayout.LayoutParams(0, 0, 1f)) // la letra, a la derecha
            addView(size("A−", "Letra más pequeña", -2), LinearLayout.LayoutParams(dp(52), dp(44)))
            addView(size("A+", "Letra más grande", 2), LinearLayout.LayoutParams(dp(52), dp(44)).apply { marginStart = dp(8) })
        }
    }

    /** Dos pasos: qué se escucha, y cómo se oye la traducción. */
    private fun buildControls(): LinearLayout {
        // En un teléfono estrecho, tres botones por fila necesitan la letra un poco menor.
        val letter = if (tight) 12f else 14f
        fun choice(title: String, action: () -> Unit) =
            button(title, letter, action).apply {
                maxLines = 1
                setPadding(dp(4), dp(8), dp(4), dp(6))
                if (wide) setAutoSizeTextTypeUniformWithConfiguration(10, 14, 1, android.util.TypedValue.COMPLEX_UNIT_SP)
                else centerWithIcon()
            }
        modes = Mode.values().associateWith { mode -> choice(mode.title) { withStart { controller.chooseMode(mode) } } }
        cameraButton = choice("Cámara") { startActivity(Intent(this, CameraActivity::class.java)) }
        val all = with(modes) { listOf(getValue(Mode.MICROPHONE), getValue(Mode.VIDEOS), cameraButton, getValue(Mode.CONVERSATION), getValue(Mode.WRITE)) }
        // En vertical, dos filas: todos seguidos quedarían apretados.
        val bar = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        all.chunked(if (wide) 5 else 3).forEachIndexed { at, views ->
            bar.addView(LinearLayout(this).apply {
                isBaselineAligned = false
                views.forEachIndexed { i, view ->
                    addView(view, LinearLayout.LayoutParams(0, dp(if (wide) 64 else 46), 1f).apply { if (i > 0) marginStart = dp(if (wide) 6 else 8) })
                }
            }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { if (at > 0) topMargin = dp(8) })
        }
        modeHint = label("", 14f, Look.GRAY).apply { setPadding(dp(2), dp(6), dp(2), 0) }
        val what = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(bar)
            addView(modeHint)
        }

        languageBox = DeviceBox(this, "Idioma en el que oyes la traducción") { box ->
            if (settings.writing) return@DeviceBox chooseDirection(box)
            val codes = LANGUAGES.keys.toList()
            menu(box, LANGUAGES.values.toList(), codes.indexOf(settings.language)) {
                withStart { controller.chooseLanguage(codes[it]) }
            }
        }
        languageBox.typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        outputBox = DeviceBox(this, "Por dónde se oye la voz", ::chooseOutput)
        testButton = button("Probar", 15f) { controller.testVoice(settings.language) }.apply { minWidth = dp(76) }
        faceButton = button("Abrir la pantalla cara a cara", 15f) { face(true) }.apply {
            paintButton(false)
            icon(R.drawable.ic_talk, Look.DARK)
            setPadding(dp(14), 0, dp(14), 0)
        }
        spoken = LevelBar(this)
        val how = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = Look.box(context, Color.WHITE, Look.LINE, 12)
            setPadding(dp(12), dp(10), dp(12), dp(12))
            fun row(first: View, last: View?, gap: Int) = addView(LinearLayout(context).apply {
                addView(first, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                last?.let { addView(it, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).apply { marginStart = dp(8) }) }
            }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(gap) })
            fun caption(text: String, gap: Int) {
                if (!wide) addView(label(text, 13f, Look.GRAY), LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).apply { topMargin = dp(gap) })
            }
            caption("Idioma de la traducción", 0)
            row(languageBox, null, if (wide) 0 else 4)
            val shared = childCount
            caption("La voz suena por", 10)
            row(outputBox, testButton, if (wide) 8 else 4)
            addView(spoken, LinearLayout.LayoutParams(MATCH_PARENT, dp(4)).apply { topMargin = dp(8) })
            voiceSettings.clear()
            for (i in shared until childCount) voiceSettings += getChildAt(i)
        }
        return LinearLayout(this).apply {
            orientation = if (wide) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            if (wide) {
                what.addView(faceButton, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(6) })
                addView(what, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.3f))
                addView(how, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f).apply { marginStart = dp(12) })
            } else {
                addView(what)
                addView(how, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(10) })
                addView(faceButton, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(8) })
            }
        }
    }

    /** Icono y texto juntos en el centro del botón. */
    private fun TextView.centerWithIcon() {
        gravity = Gravity.CENTER_VERTICAL or Gravity.START
        val gap = dp(if (tight) 5 else 8)
        compoundDrawablePadding = gap
        addOnLayoutChangeListener { view, left, _, right, _, _, _, _, _ ->
            val side = maxOf(dp(2), (right - left - dp(if (tight) 18 else 22) - gap - paint.measureText(text.toString()).toInt()) / 2)
            if (view.paddingLeft != side) view.post { setPadding(side, 0, 0, 0) }
        }
    }

    /** Arriba se escribe y debajo sale la traducción; en horizontal, una al lado de la otra. */
    private fun buildWriting(): View {
        fun small(text: String, action: () -> Unit) = button(text, 15f, action).apply {
            minHeight = dp(40)
            setPadding(dp(14), 0, dp(14), 0)
            paintButton(false)
        }
        fun card(content: View, vararg buttons: TextView) = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = Look.box(context, Color.WHITE, Look.LINE, 12)
            setPadding(dp(12), dp(8), dp(12), dp(10))
            addView(content, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(LinearLayout(context).apply {
                buttons.forEachIndexed { i, button ->
                    addView(button, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).apply { if (i > 0) marginStart = dp(8) })
                }
            }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(6) })
        }
        input = EditText(this).apply {
            hint = "Escribe o pega aquí"
            setHintTextColor(Look.GRAY)
            setTextColor(Look.INK)
            background = null
            gravity = Gravity.TOP or Gravity.START
            setPadding(0, 0, 0, 0)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setText(controller.input)
            setSelection(text.length)
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) = Unit
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) = Unit
                override fun afterTextChanged(s: Editable?) { controller.input = s.toString() }
            })
        }
        result = label("", 16f, Look.INK).apply { setTextIsSelectable(true) }
        sayButton = small("Oír") { controller.sayWritten() }
        resultButtons = listOf(sayButton, small("Copiar") { copy(controller.written) }, small("Compartir") { share(controller.written) })
        outputCard = card(ScrollView(this).apply { defaultFocusHighlightEnabled = false; addView(result) }, *resultButtons.toTypedArray())
        return LinearLayout(this).apply {
            orientation = if (wide) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            val params = { first: Boolean ->
                if (wide) LinearLayout.LayoutParams(0, MATCH_PARENT, 1f).apply { if (!first) marginStart = dp(12) }
                else LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f).apply { if (!first) topMargin = dp(8) }
            }
            addView(card(input, small("Pegar", ::paste), small("Borrar") { controller.eraseWritten() }), params(true))
            addView(outputCard, params(false))
        }
    }

    private fun paste() {
        val text = getSystemService(ClipboardManager::class.java)!!.primaryClip?.getItemAt(0)?.coerceToText(this)
        if (text.isNullOrEmpty()) return controller.notice("No hay nada copiado.")
        input.text.replace(minOf(input.selectionStart, input.selectionEnd).coerceAtLeast(0), maxOf(input.selectionStart, input.selectionEnd).coerceAtLeast(0), text.toString())
    }

    private fun chooseDirection(box: DeviceBox) {
        val codes = DIRECTIONS.keys.toList()
        menu(box, DIRECTIONS.values.toList(), codes.indexOf(settings.direction)) {
            settings.direction = codes[it]
            showDevices()
            if (controller.written.isNotEmpty()) toggle() // corrige lo que ya estaba traducido
        }
    }

    override fun showWritten() {
        if (input.text.toString() != controller.input) { input.setText(controller.input); input.setSelection(input.text.length) }
        val size = maxOf(16f, settings.fontSize * 0.75f)
        val text = controller.written
        input.textSize = size
        result.textSize = if (text.isEmpty()) 15f else size
        result.setTextColor(if (text.isEmpty()) Look.GRAY else Look.INK)
        result.text = text.ifEmpty { "Aquí saldrá la traducción. Puede tener errores: confirma lo importante." }
        for (button in resultButtons) {
            button.isEnabled = text.isNotEmpty()
            button.paintButton(false)
        }
    }

    private fun buildSubtitles(): View {
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        scroll = ScrollView(this).apply {
            defaultFocusHighlightEnabled = false // si no, la ventanita flotante sale con una mancha gris
            isFillViewport = false
            isVerticalScrollBarEnabled = true
            scrollBarStyle = View.SCROLLBARS_OUTSIDE_OVERLAY
            if (Build.VERSION.SDK_INT >= 29) verticalScrollbarThumbDrawable = Look.box(context, Look.ORANGE, Look.ORANGE, 3)
            addView(list)
        }
        latest = button("↓ Ir a lo último", 14f) { following = true; goToLatest() }.apply {
            setTextColor(Color.WHITE)
            background = Look.touchable(context, Look.box(context, Look.DARK, Look.DARK, 22))
            setPadding(dp(16), 0, dp(16), 0)
            visibility = View.GONE
        }
        scroll.setOnScrollChangeListener { _, _, y, _, old ->
            val end = y >= list.height - scroll.height - dp(8)
            if (end) following = true else if (y < old) following = false
            latest.visibility = if (following || small) View.GONE else View.VISIBLE
        }
        list.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> if (following) list.post(::goToLatest) }
        scroll.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> if (following) list.post(::goToLatest) }
        return FrameLayout(this).apply {
            addView(scroll, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            addView(latest, FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL)
                .apply { bottomMargin = dp(4) })
        }
    }

    private fun goToLatest() { scroll.scrollTo(0, maxOf(0, list.height - scroll.height)) }

    private fun buildFooter(): View {
        start = button("Iniciar", 17f) { toggle() }.apply { minWidth = dp(130); minHeight = dp(48) }
        status = label("", 14f, Look.GRAY).apply {
            maxLines = 4
            ellipsize = TextUtils.TruncateAt.END
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        heard = LevelBar(this)
        val right = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(status)
            addView(heard, LinearLayout.LayoutParams(MATCH_PARENT, dp(4)).apply { topMargin = dp(6) })
        }
        return LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(8), 0, dp(12))
            addView(start)
            addView(right, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f).apply { marginStart = dp(14) })
        }
    }

    private fun face(on: Boolean) {
        facing = on
        arrange()
        showState()
        showSubtitles()
    }

    /** Enseña solo lo que toca en cada momento. */
    private fun arrange() {
        val talking = settings.conversation
        if (!talking) facing = false
        face.visibility = if (facing && !small) View.VISIBLE else View.GONE
        faceButton.visibility = if (talking) View.VISIBLE else View.GONE
        val write = settings.writing
        val focused = write && typing // con el teclado abierto, todo el sitio es para escribir
        controls.visibility = if (hidden || small || focused) View.GONE else View.VISIBLE
        subtitles.visibility = if (write) View.GONE else View.VISIBLE
        writing.visibility = if (write) View.VISIBLE else View.GONE
        outputCard.visibility = if (focused && !wide) View.GONE else View.VISIBLE
        for (view in voiceSettings) view.visibility = if (write) View.GONE else View.VISIBLE
        heard.visibility = if (write) View.GONE else View.VISIBLE
        header.visibility = if (small || focused && wide) View.GONE else View.VISIBLE
        toolbar.visibility = if (small || focused && !wide) View.GONE else View.VISIBLE
        footer.visibility = if (small) View.GONE else View.VISIBLE
        controlsButton.text = if (hidden) "Mostrar ajustes" else "Ocultar ajustes"
        controlsButton.icon(if (hidden) R.drawable.ic_more else R.drawable.ic_less, if (wide) Color.WHITE else Look.DARK)
    }

    // --- lo que se ve ---

    override fun showDevices() {
        arrange()
        for ((view, picture, chosen) in modes.map { (mode, view) -> Triple(view, mode.icon, mode == controller.mode) } +
            Triple(cameraButton, R.drawable.ic_camera, false)) {
            view.paintButton(chosen)
            val drawing = getDrawable(picture)!!.mutate().apply { setTint(view.currentTextColor); dp(if (tight && !wide) 18 else 22).let { setBounds(0, 0, it, it) } }
            if (wide) view.setCompoundDrawablesRelative(null, drawing, null, null)
            else view.setCompoundDrawablesRelative(drawing, null, null, null)
        }
        val theirs = LANGUAGES.filterKeys { it != settings.language }.values.first().lowercase()
        modeHint.text = when (controller.mode) {
            Mode.MICROPHONE -> "Traduce a quien habla $theirs cerca de ti."
            Mode.VIDEOS -> "Traduce lo que suena en YouTube, Chrome y otras apps."
            Mode.WRITE -> "Traduce un mensaje o cualquier texto que escribas."
            Mode.CONVERSATION -> "Hablen por turnos. La otra persona oye el $theirs por el altavoz."
        }
        val chosen = settings.output
        languageBox.show(if (settings.writing) DIRECTIONS.getValue(settings.direction)
            else "Oír en ${LANGUAGES.getValue(settings.language).lowercase()}")
        outputBox.show(when (chosen) { null -> SILENT; "" -> DEFAULT; else -> chosen })
        testButton.isEnabled = chosen != null
        testButton.paintButton(false)
    }

    override fun showState() {
        val running = controller.running
        start.text = if (settings.writing) "Traducir" else if (running) "Pausar" else "Iniciar"
        start.setTextColor(if (running) Look.DARK else Color.WHITE)
        start.background = Look.touchable(this, Look.box(this, if (running) Color.WHITE else Look.DARK, Look.DARK, 10, 2f), !running)
        status.text = controller.status
        waiting = controller.waiting
        if (waiting && !controller.isError) status.text = "Espera, está hablando la voz."
        // La otra persona también tiene que saber cuándo hablar.
        face.showState(running, if (waiting) "Espera… · Please wait…" else controller.status)
        status.setTextColor(if (controller.isError) Look.ERROR else Look.GRAY)
        if (running) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setPictureInPictureParams(floating())
    }

    override fun showSubtitles() {
        val rows = controller.finals.toList() + listOfNotNull(controller.partial)
        if (facing) face.showSubtitles(rows, settings.fontSize.toFloat(), settings.language)
        val shown = if (small) rows.takeLast(3) else rows
        if (shown.isEmpty()) {
            list.removeAllViews()
            list.addView(label("1. Elige qué quieres traducir.\n2. Elige el idioma de la traducción.\n3. Pulsa Iniciar.\n\n" +
                "Aquí la verás. Puede tener errores: confirma lo importante.", 16f, Look.GRAY).apply { setLineSpacing(0f, 1.15f) })
            return
        }
        if (list.getChildAt(0) is TextView) list.removeAllViews()
        while (list.childCount > shown.size) list.removeViewAt(0)
        while (list.childCount < shown.size) list.addView(newRow())
        val size = if (small) 15f else settings.fontSize.toFloat()
        shown.forEachIndexed { i, subtitle ->
            val row = list.getChildAt(i) as LinearLayout
            row.tag = subtitle
            row.isEnabled = subtitle.final && !small
            val mine = subtitle.source == settings.language // lo que dices tú va a la derecha, como en un chat
            val spanish = subtitle.source == "es"
            val translated = row.getChildAt(0) as TextView
            val original = row.getChildAt(1) as TextView
            translated.set(if (spanish) subtitle.english else subtitle.spanish, size, mine)
            translated.setTextColor(if (subtitle.final) Look.INK else Look.DARK)
            original.set(if (spanish) subtitle.spanish else subtitle.english, maxOf(12f, size / 2), mine)
            original.visibility = if (settings.showOriginal && !small) View.VISIBLE else View.GONE
        }
    }

    private fun newRow() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(0, 0, dp(10), dp(8))
        background = Look.touchable(context, null)
        defaultFocusHighlightEnabled = false
        setOnClickListener { controller.repeat(tag as Subtitle) }
        setOnLongClickListener { copy((tag as Subtitle).text()); true }
        addView(label("", 16f, Look.INK), LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        addView(label("", 12f, Look.GRAY), LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
    }

    private fun TextView.set(value: String, size: Float, right: Boolean) {
        if (text.toString() != value) text = value
        textSize = size
        gravity = if (right) Gravity.END else Gravity.START
    }

    private fun updateLevels() {
        if (waiting != controller.waiting) showState()
        // Raíz cuadrada: la voz normal ocupa media barra en vez de un hilo.
        heard.set(if (controller.running) kotlin.math.sqrt(controller.takeLevel()) else 0f)
        spoken.set(if (controller.speaking) 0.7f else 0f)
        val say = if (controller.speaking) "Parar" else "Oír"
        if (settings.writing && sayButton.text != say) sayButton.text = say
    }

    // --- menús ---

    private fun menu(anchor: View, names: List<String>, chosen: Int, choose: (Int) -> Unit) = PopupMenu(this, anchor).apply {
        names.forEachIndexed { i, name -> menu.add(1, i, i, name).isChecked = i == chosen }
        menu.setGroupCheckable(1, true, true)
        setOnMenuItemClickListener { choose(it.itemId); true }
        show()
    }

    private fun chooseOutput(box: DeviceBox) {
        val chosen = settings.output
        // Si la elegida está desconectada ahora mismo, se conserva la elección.
        val names = listOf(null, "") + (controller.devices.speakers().keys + setOfNotNull(chosen?.ifEmpty { null }))
        menu(box, names.map { when (it) { null -> SILENT; "" -> DEFAULT; else -> it } }, names.indexOf(chosen)) {
            controller.chooseOutput(names[it])
        }
    }

    /** Al tocar una voz se oye una muestra; la última que toques es la que queda. */
    private fun chooseVoice(language: String) {
        val found = controller.voices(language)
        val title = if (language == "es") "Voz en español" else "Voz en inglés"
        if (found.isEmpty()) return controller.notice("No hay voces para elegir. Instálalas en Opciones → Instalar más voces.")
        val names = listOf("") + found.keys
        choose(title, listOf("Predeterminada") + found.values, names.indexOf(settings.voice(language))) { controller.chooseVoice(language, names[it]) }
    }

    private fun choose(title: String, names: List<String>, chosen: Int, pick: (Int) -> Unit) {
        AlertDialog.Builder(this).setTitle(title)
            .setSingleChoiceItems(names.toTypedArray(), maxOf(0, chosen)) { _, i -> pick(i) }
            .setPositiveButton("Listo", null).show()
    }

    private fun showOptions(anchor: View) = PopupMenu(this, anchor).apply {
        fun option(label: String, on: Boolean, change: (Boolean) -> Unit) = menu.add(label).apply {
            isCheckable = true
            isChecked = on
            setOnMenuItemClickListener { change(!on); true }
        }
        fun action(label: String, run: () -> Unit) = menu.add(label).setOnMenuItemClickListener { run(); true }
        option("Mostrar el texto original", settings.showOriginal) { settings.showOriginal = it; showSubtitles() }
        option("Guardar la conversación en .txt", settings.keepTranscript) {
            settings.keepTranscript = it
            if (it) controller.notice("Se guardará lo que se diga. Pide permiso y no lo uses con datos de clientes.")
        }
        option("No escuchar mientras habla la voz", settings.muteWhileSpeaking) { settings.muteWhileSpeaking = it }
        option("Bajar el vídeo mientras habla la voz", settings.lowerVideo) { controller.setLowerVideo(it) }
        action("Elegir el micrófono") {
            val names = listOf("") + controller.devices.microphones().keys
            choose("Micrófono", names.map { it.ifEmpty { "Automático" } }, names.indexOf(settings.microphone)) { controller.chooseMicrophone(names[it]) }
        }
        action("Elegir la voz en español") { chooseVoice("es") }
        action("Elegir la voz en inglés") { chooseVoice("en") }
        val speeds = menu.addSubMenu("Velocidad de la voz")
        for ((value, name) in listOf(0 to "Pausada", 2 to "Normal", 4 to "Rápida")) {
            speeds.add(2, value, Menu.NONE, name).apply {
                isChecked = settings.voiceSpeed == value
                setOnMenuItemClickListener { settings.voiceSpeed = value; true }
            }
        }
        speeds.setGroupCheckable(2, true, true)
        if (controller.finals.isNotEmpty()) {
            action("Copiar la conversación") { copy(controller.text()) }
            action("Compartir la conversación") { share(controller.text()) }
            action("Borrar la conversación") { confirmClear() }
        }
        action("Instalar más voces") { open(Intent("com.android.settings.TTS_SETTINGS")) }
        action("Abrir la carpeta de conversaciones") { openFolder() }
        action("Compartir el registro de errores") { shareLog() }
        show()
    }

    private fun open(intent: Intent) = try {
        startActivity(intent)
    } catch (_: RuntimeException) {
        controller.notice("Tu teléfono no deja abrir esto desde aquí.")
    }

    private fun openFolder() {
        val folder = DocumentsContract.buildDocumentUri(
            "com.android.externalstorage.documents", "primary:Documents/${Transcript.FOLDER}")
        try {
            startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(folder, DocumentsContract.Document.MIME_TYPE_DIR))
        } catch (_: RuntimeException) {
            controller.notice("Las conversaciones están en la app Archivos → Documentos → ${Transcript.FOLDER}.")
        }
    }

    private fun copy(text: String) {
        getSystemService(ClipboardManager::class.java)!!.setPrimaryClip(ClipData.newPlainText("Traductor en vivo", text))
        if (Build.VERSION.SDK_INT < 33) Toast.makeText(this, "Copiado", Toast.LENGTH_SHORT).show() // después, Android ya avisa
    }

    private fun share(text: String) =
        open(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null))

    private fun confirmClear() {
        AlertDialog.Builder(this).setTitle("¿Borrar la conversación?")
            .setMessage("Se borra lo que se ve en pantalla. Los archivos .txt guardados no se borran.")
            .setPositiveButton("Borrar") { _, _ -> controller.clear() }
            .setNegativeButton("Cancelar", null).show()
    }

    private fun shareLog() {
        val log = (application as App).log
        if (!log.exists()) return controller.notice("No hay errores registrados.")
        share(log.readText().takeLast(50_000))
    }

    // --- iniciar: permisos, descarga y captura ---

    private fun toggle() = when {
        settings.writing -> {
            getSystemService(InputMethodManager::class.java)!!.hideSoftInputFromWindow(input.windowToken, 0)
            input.clearFocus()
            if (controller.input.isBlank()) controller.translateInput() else withDownload(controller.download, controller::translateInput)
        }
        controller.running -> controller.stop()
        else -> begin()
    }

    /** Si al cambiar hace falta un permiso o una descarga para seguir, se pregunta en el momento. */
    private fun withStart(change: () -> Unit) {
        val was = controller.running
        change()
        if (was && !controller.running && (controller.needsProjection || controller.download > 0)) begin()
    }

    private fun begin() {
        val wanted = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= 33) wanted += Manifest.permission.POST_NOTIFICATIONS
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            return requestPermissions(wanted.toTypedArray(), 1)
        }
        withDownload(controller.download, ::capture)
    }

    private fun capture() {
        if (!controller.needsProjection) return ListenService.start(this, null)
        val manager = getSystemService(MediaProjectionManager::class.java)!!
        // Toda la pantalla: con «una sola app» no se oiría el resto.
        val request = if (Build.VERSION.SDK_INT >= 34)
            manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
            else manager.createScreenCaptureIntent()
        startActivityForResult(request, 2)
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) return begin()
        controller.notice("Sin permiso de micrófono no puedo escuchar.")
        if (!shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO)) {
            AlertDialog.Builder(this).setTitle("Falta el permiso de micrófono")
                .setMessage("Ábrelo en Permisos → Micrófono → Permitir. Android también lo exige para escuchar los vídeos.")
                .setPositiveButton("Abrir ajustes") { _, _ ->
                    open(Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
                }.setNegativeButton("Ahora no", null).show()
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        if (code != 2) return
        if (result == RESULT_OK && data != null) ListenService.start(this, data)
        else controller.notice("Para traducir vídeos hay que permitir compartir. Solo se usa el sonido: no se graba la pantalla.")
    }

    // --- ventana flotante ---

    private fun floating(): PictureInPictureParams = PictureInPictureParams.Builder().apply {
        setAspectRatio(Rational(16, 9))
        val name = if (controller.running) "Pausar" else "Continuar"
        val icon = Icon.createWithResource(this@MainActivity, if (controller.running) R.drawable.ic_pause else R.drawable.ic_play)
        setActions(listOf(RemoteAction(icon, name, name, ListenService.toggle(this@MainActivity))))
        if (Build.VERSION.SDK_INT >= 31) setAutoEnterEnabled(controller.running)
    }.build()

    private fun minimize() {
        if (packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE) &&
            runCatching { enterPictureInPictureMode(floating()) }.getOrDefault(false)) return
        moveTaskToBack(true)
    }

    /** Al salir a otra app, los subtítulos quedan flotando encima. */
    override fun onUserLeaveHint() {
        if (Build.VERSION.SDK_INT < 31 && controller.running) minimize()
    }

    override fun onPictureInPictureModeChanged(floating: Boolean, configuration: Configuration) {
        small = floating
        if (!floating) {
            // Al ampliarla, la pantalla vuelve a verse. Si no, es que se cerró: no debe quedar el micrófono abierto.
            if (visible) leftFloating = true else closeAll()
        }
        following = true
        arrange()
        list.removeAllViews()
        showSubtitles()
    }

    override fun onConfigurationChanged(configuration: Configuration) {
        super.onConfigurationChanged(configuration)
        if (small || isInPictureInPictureMode) return
        // Conectar un teclado también avisa aquí: rehacer la pantalla cortaría lo que se está escribiendo.
        if (size(configuration) == built) return
        val cursor = if (input.hasFocus()) input.selectionStart else -1
        build() // en horizontal, las tarjetas van en una fila como en Windows
        refresh()
        if (cursor >= 0) {
            input.requestFocus()
            input.setSelection(cursor.coerceAtMost(input.text.length))
        }
    }

    private fun size(configuration: Configuration) = configuration.screenWidthDp to configuration.screenHeightDp

    private companion object {
        val LANGUAGES = linkedMapOf("es" to "Español", "en" to "Inglés")
        const val SILENT = "Sin voz (solo subtítulos)"
        const val DEFAULT = "Automático"
    }
}
