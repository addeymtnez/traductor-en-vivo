package app.traductorenvivo

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.Matrix
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.MotionEvent
import android.view.OrientationEventListener
import android.view.Surface
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.TorchState
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlin.concurrent.thread

/** Traduce el texto de una foto. Se lee y se traduce dentro del teléfono: la foto no se guarda ni se envía. */
class CameraActivity : ComponentActivity(), Writer.Listener {
    private val controller get() = (application as App).controller
    private val settings get() = controller.settings
    private val reader by lazy { TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS) }
    private lateinit var writer: Writer

    private lateinit var root: LinearLayout
    private lateinit var body: LinearLayout
    private lateinit var stage: FrameLayout
    private lateinit var panel: LinearLayout
    private lateinit var preview: PreviewView
    private lateinit var photo: PhotoView
    private lateinit var directionBox: DeviceBox
    private lateinit var cameraRow: View
    private lateinit var photoRow: View
    private lateinit var shutter: TextView
    private lateinit var light: TextView
    private lateinit var originalButton: TextView
    private lateinit var sayButton: TextView
    private lateinit var copyButton: TextView
    private lateinit var again: TextView
    private lateinit var status: TextView

    private var provider: ProcessCameraProvider? = null
    private var camera: Camera? = null
    private var capture: ImageCapture? = null
    private var orientation: OrientationEventListener? = null
    private var shot = 0 // cambia con cada foto: lo que llegue de una anterior se ignora
    private var turn = 0
    private var bitmap: Bitmap? = null
    private var found = emptyList<Paragraph>()
    private var chosen = emptyList<Paragraph>()
    private var source = "en"
    private var notice = ""

    /** Traducción de la foto, para copiarla u oírla. */
    var translated = ""
        private set
    val message get() = status.text.toString()
    val sizes get() = photo.sizes
    val showingPhoto get() = bitmap != null

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        writer = Writer(noBackupFilesDir, this)
        controller.openPhoto()
        notice = controller.status
        build()
        arrange()
        orientation = object : OrientationEventListener(this) {
            override fun onOrientationChanged(degrees: Int) {
                if (degrees == ORIENTATION_UNKNOWN) return
                // La foto sale derecha aunque el giro de la pantalla esté bloqueado.
                capture?.targetRotation = when (degrees) {
                    in 45..134 -> Surface.ROTATION_270
                    in 135..224 -> Surface.ROTATION_180
                    in 225..314 -> Surface.ROTATION_90
                    else -> Surface.ROTATION_0
                }
            }
        }
        if (allowed()) openCamera() else requestPermissions(arrayOf(Manifest.permission.CAMERA), 1)
        root.post(object : Runnable {
            override fun run() {
                if (isDestroyed) return
                val say = if (controller.speaking) "Parar" else "Oír"
                if (sayButton.text != say) sayButton.text = say
                // Avisos de la voz, por ejemplo si falta instalarla.
                if (controller.isError && controller.status != notice) { notice = controller.status; show(notice, true) }
                root.postDelayed(this, 100)
            }
        })
    }

    override fun onStart() { super.onStart(); orientation?.enable() }

    override fun onStop() {
        orientation?.disable()
        controller.quiet()
        super.onStop()
    }

    override fun onDestroy() {
        controller.closePhoto()
        writer.close()
        reader.close()
        super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        // Desde la foto se vuelve a la cámara, como en otras apps.
        @Suppress("DEPRECATION")
        if (showingPhoto) another() else super.onBackPressed()
    }

    // --- pantalla ---

    private fun build() {
        preview = PreviewView(this).apply {
            scaleType = PreviewView.ScaleType.FIT_CENTER
            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
            setOnTouchListener(::focus)
        }
        photo = PhotoView(this)
        stage = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            addView(preview)
            addView(photo)
        }
        directionBox = DeviceBox(this, "De qué idioma a cuál se traduce la foto", ::chooseDirection)
        directionBox.typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        directionBox.show(DIRECTIONS.getValue(settings.photoDirection))

        shutter = button("Tomar foto", 17f, ::take).apply { setTextColor(Color.WHITE); fill(); icon(R.drawable.ic_camera) }
        light = small("Luz") { camera?.let { it.cameraControl.enableTorch(it.cameraInfo.torchState.value != TorchState.ON) } }
        cameraRow = row(small("Galería", ::pick), shutter, light, main = shutter)
        originalButton = small("Ver original") {
            photo.original = !photo.original
            originalButton.text = if (photo.original) "Ver traducción" else "Ver original"
        }
        sayButton = small("Oír") { controller.say(translated, if (source == "es") "en" else "es") }
        copyButton = small("Copiar", ::copy)
        again = button("Otra foto", 17f, ::another).apply { setTextColor(Color.WHITE); fill(); icon(R.drawable.ic_camera) }
        photoRow = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(row(originalButton, sayButton, copyButton, main = originalButton))
            addView(again, LinearLayout.LayoutParams(MATCH_PARENT, dp(50)).apply { topMargin = dp(8) })
        }
        status = label("", 14f, Look.GRAY).apply { accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(10), dp(14), dp(12))
            addView(status, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            for (view in listOf(directionBox, cameraRow, photoRow))
                addView(view, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(8) })
        }
        body = LinearLayout(this).apply { addView(stage); addView(panel) }
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.WHITE)
            addView(LinearLayout(context).apply {
                gravity = Gravity.CENTER_VERTICAL
                setBackgroundColor(Look.HEADER)
                addView(label("Cámara", 20f, Color.WHITE, bold = true).apply { setPadding(dp(16), 0, 0, 0) }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                addView(button("Salir", 15f, ::finish).apply {
                    setTextColor(Color.WHITE)
                    background = Look.touchable(context, null, light = true)
                    setPadding(dp(16), 0, dp(16), 0)
                }, LinearLayout.LayoutParams(WRAP_CONTENT, dp(52)))
            })
            addView(body, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        }
        setContentView(root)
        ready()
    }

    /** En horizontal, los botones van al lado de la foto. */
    private fun arrange() {
        val wide = resources.configuration.screenWidthDp >= 600
        body.orientation = if (wide) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        stage.layoutParams = if (wide) LinearLayout.LayoutParams(0, MATCH_PARENT, 1f) else LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f)
        panel.layoutParams = LinearLayout.LayoutParams(if (wide) dp(300) else MATCH_PARENT, if (wide) MATCH_PARENT else WRAP_CONTENT)
    }

    override fun onConfigurationChanged(configuration: Configuration) {
        super.onConfigurationChanged(configuration)
        arrange()
    }

    private fun small(text: String, action: () -> Unit) = button(text, 15f, action).apply { minHeight = dp(50); paintButton(false) }

    private fun TextView.fill() { background = Look.touchable(context, Look.box(context, Look.DARK, Look.DARK, 10), light = true) }

    private fun TextView.icon(drawing: Int) {
        val picture = getDrawable(drawing)!!.mutate().apply { setTint(Color.WHITE); setBounds(0, 0, dp(22), dp(22)) }
        text = android.text.SpannableString("   $text").apply { // así el icono y el texto quedan juntos en el centro
            setSpan(android.text.style.ImageSpan(picture, android.text.style.ImageSpan.ALIGN_BOTTOM), 0, 1, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        contentDescription = text.toString().trim()
    }

    private fun row(vararg views: View, main: View) = LinearLayout(this).apply {
        isBaselineAligned = false // con icono, el botón bajaría y saldría cortado
        views.forEachIndexed { i, view ->
            addView(view, LinearLayout.LayoutParams(0, dp(50), if (view === main) 1.7f else 1f).apply { if (i > 0) marginStart = dp(8) })
        }
    }

    private fun ready() {
        val camera = bitmap == null
        preview.visibility = if (camera) View.VISIBLE else View.INVISIBLE
        photo.visibility = if (camera) View.GONE else View.VISIBLE
        cameraRow.visibility = if (camera) View.VISIBLE else View.GONE
        photoRow.visibility = if (camera) View.GONE else View.VISIBLE
        shutter.isEnabled = capture != null
        shutter.alpha = if (capture != null) 1f else 0.5f
        light.isEnabled = this.camera?.cameraInfo?.hasFlashUnit() == true
        light.paintButton(false)
        originalButton.text = "Ver original"
        for (view in listOf(originalButton, sayButton, copyButton)) {
            view.isEnabled = translated.isNotEmpty()
            view.paintButton(false)
        }
    }

    private fun show(text: String, error: Boolean = false) {
        status.text = text
        status.setTextColor(if (error) Look.ERROR else Look.GRAY)
    }

    private fun chooseDirection(box: DeviceBox) {
        val codes = DIRECTIONS.keys.toList()
        PopupMenu(this, box).apply {
            DIRECTIONS.values.forEachIndexed { i, name -> menu.add(1, i, i, name).isChecked = codes[i] == settings.photoDirection }
            menu.setGroupCheckable(1, true, true)
            setOnMenuItemClickListener {
                settings.photoDirection = codes[it.itemId]
                directionBox.show(DIRECTIONS.getValue(settings.photoDirection))
                if (showingPhoto && found.isNotEmpty()) translate()
                true
            }
            show()
        }
    }

    // --- cámara ---

    private fun allowed() = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    @Deprecated("Deprecated in Java")
    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        @Suppress("DEPRECATION")
        super.onRequestPermissionsResult(code, permissions, results)
        if (allowed()) return openCamera()
        show("Sin permiso de cámara no puedo tomar fotos. Puedes elegir una de la galería.", true)
        if (!shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)) {
            AlertDialog.Builder(this).setTitle("Falta el permiso de cámara")
                .setMessage("Ábrelo en Permisos → Cámara → Permitir. También puedes elegir una foto de la galería.")
                .setPositiveButton("Abrir ajustes") { _, _ ->
                    startActivity(Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
                }.setNegativeButton("Ahora no", null).show()
        }
    }

    override fun onResume() {
        super.onResume()
        if (provider == null && allowed()) openCamera() // al volver de los ajustes con el permiso dado
    }

    private fun openCamera() {
        show("Abriendo la cámara…")
        val opening = ProcessCameraProvider.getInstance(this)
        opening.addListener({
            if (isDestroyed) return@addListener
            try {
                provider = opening.get()
                if (!showingPhoto) bind()
            } catch (e: Exception) {
                noCamera(e)
            }
        }, mainExecutor)
    }

    private fun bind() {
        val provider = provider ?: return
        try {
            provider.unbindAll()
            val picture = ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build()
            val seen = Preview.Builder().build().also { it.surfaceProvider = preview.surfaceProvider }
            camera = provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, seen, picture)
            capture = picture
            show(HELP)
        } catch (e: Exception) {
            noCamera(e)
        }
        ready()
    }

    private fun noCamera(e: Exception) {
        camera = null
        capture = null
        show("No pude abrir la cámara (${e.message}). Elige una foto de la galería.", true)
        ready()
    }

    /** Tocar la imagen enfoca ahí. */
    @SuppressLint("ClickableViewAccessibility")
    private fun focus(view: View, event: MotionEvent): Boolean {
        if (event.action == MotionEvent.ACTION_UP) camera?.cameraControl?.startFocusAndMetering(
            FocusMeteringAction.Builder(preview.meteringPointFactory.createPoint(event.x, event.y)).build())
        return true
    }

    private fun take() {
        val camera = capture ?: return
        val mine = ++shot
        shutter.isEnabled = false // un segundo toque tomaría otra
        show("No muevas el teléfono…")
        camera.takePicture(mainExecutor, object : ImageCapture.OnImageCapturedCallback() {
            override fun onCaptureSuccess(image: ImageProxy) {
                thread(name = "foto") {
                    val result = runCatching { image.use { upright(it.toBitmap(), it.imageInfo.rotationDegrees) } }
                    runOnUiThread {
                        if (mine != shot || isDestroyed) return@runOnUiThread
                        result.onSuccess(::read).onFailure { failed(it) }
                    }
                }
            }
            override fun onError(e: ImageCaptureException) { if (mine == shot) failed(e) }
        })
    }

    private fun failed(e: Throwable) {
        ready()
        show("No salió la foto (${e.message}). Prueba otra vez.", true)
    }

    private fun upright(taken: Bitmap, degrees: Int): Bitmap {
        val scale = minOf(1f, MAX_SIDE.toFloat() / maxOf(taken.width, taken.height))
        val turn = Matrix().apply { postScale(scale, scale); postRotate(degrees.toFloat()) }
        return Bitmap.createBitmap(taken, 0, 0, taken.width, taken.height, turn, true)
    }

    private fun another() {
        shot++
        writer.cancel()
        controller.quiet()
        bitmap = null
        found = emptyList()
        translated = ""
        photo.show(null)
        if (allowed()) { if (provider == null) openCamera() else bind() }
        ready()
    }

    // --- galería ---

    private fun pick() {
        val request = if (Build.VERSION.SDK_INT >= 33) Intent(android.provider.MediaStore.ACTION_PICK_IMAGES)
            else Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE)
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(request, 2)
        } catch (_: RuntimeException) {
            show("Tu teléfono no deja abrir la galería desde aquí.", true)
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(code, result, data)
        val uri = data?.data
        if (code != 2 || result != Activity.RESULT_OK || uri == null) return
        val mine = ++shot
        show("Abriendo la foto…")
        thread(name = "foto") {
            val opened = runCatching {
                ImageDecoder.decodeBitmap(ImageDecoder.createSource(contentResolver, uri)) { decoder, info, _ ->
                    val scale = minOf(1f, MAX_SIDE.toFloat() / maxOf(info.size.width, info.size.height))
                    decoder.setTargetSize((info.size.width * scale).toInt().coerceAtLeast(1), (info.size.height * scale).toInt().coerceAtLeast(1))
                    decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                }
            }
            runOnUiThread {
                if (mine != shot || isDestroyed) return@runOnUiThread
                opened.onSuccess(::read).onFailure { show("No pude abrir esa foto. Prueba con otra.", true) }
            }
        }
    }

    // --- leer y traducir ---

    fun read(picture: Bitmap) {
        val mine = ++shot
        writer.cancel()
        controller.quiet()
        provider?.unbindAll() // gasta batería y ya no se ve
        camera = null
        capture = null
        bitmap = picture
        found = emptyList()
        translated = ""
        photo.show(picture)
        ready()
        show("Leyendo el texto…")
        reader.process(InputImage.fromBitmap(picture, 0)).addOnSuccessListener { text ->
            if (mine != shot || isDestroyed) return@addOnSuccessListener
            found = photoParagraphs(text.textBlocks.map { block ->
                block.lines.map { line -> line.text to line.cornerPoints.orEmpty().map { Spot(it.x.toFloat(), it.y.toFloat()) } }
            })
            if (found.isEmpty()) show("No encontré texto. Acércate, enfoca y toma otra foto.", true) else translate()
        }.addOnFailureListener { if (mine == shot) show("No pude leer la foto (${it.message}). Prueba otra vez.", true) }
    }

    private fun translate() {
        val (from, rest) = photoSource(found, settings.photoDirection, if (settings.language == "es") "en" else "es")
        source = from
        chosen = rest.take(MAX_PARAGRAPHS)
        translated = ""
        photo.translate(emptyList())
        controller.quiet()
        ready()
        val missing = Models.missing(noBackupFilesDir, Models.writing(source))
        show(if (missing > 0) "Falta descargar lo necesario para traducir. Hazlo con wifi y toma otra foto." else "Traduciendo…")
        withDownload(missing) {
            show("Preparando el traductor…")
            turn = writer.translate(chosen.joinToString("\n") { it.toTranslate }, source, source)
        }
    }

    override fun onWriting(message: String, error: Boolean) = runOnUiThread { if (showingPhoto) show(message, error) }

    override fun onWritten(turn: Int, text: String, source: String, done: Boolean) = runOnUiThread {
        if (turn != this.turn || !showingPhoto || isDestroyed) return@runOnUiThread
        // Cada párrafo va en su línea.
        val ready = chosen.zip(text.lines()).filter { it.second.isNotBlank() }.map { (p, line) -> p to p.finish(line) }
        photo.translate(ready)
        if (!done) return@runOnUiThread
        translated = ready.joinToString("\n") { it.second }
        photo.contentDescription = translated
        ready()
        show(if (source == "es") "Traducido del español al inglés." else "Traducido del inglés al español.")
    }

    private fun copy() {
        getSystemService(ClipboardManager::class.java)!!.setPrimaryClip(ClipData.newPlainText("Traductor en vivo", translated))
        if (Build.VERSION.SDK_INT < 33) Toast.makeText(this, "Copiado", Toast.LENGTH_SHORT).show()
    }

    companion object {
        private const val HELP = "Apunta al texto y toma la foto. Toca la imagen para enfocar."
        private const val MAX_SIDE = 2600 // suficiente para letra pequeña
        private const val MAX_PARAGRAPHS = 80
    }
}
