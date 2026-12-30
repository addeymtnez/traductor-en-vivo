package app.traductorenvivo

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.view.View
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin

/** La foto con la traducción pintada encima del texto. Se amplía con dos dedos o con dos toques. */
@SuppressLint("ViewConstructor")
class PhotoView(context: Context) : View(context) {
    /** [from] y [to]: hasta dónde hay que tapar por los lados. [left]: dónde empieza el texto. */
    private class Patch(val paragraph: Paragraph, val layout: StaticLayout, val back: Int, val from: Float, val to: Float, val left: Float)

    private var photo: Bitmap? = null
    private var patches = emptyList<Patch>()
    private val smooth = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
    private val place = Matrix()
    private var zoom = 1f
    private var moveX = 0f
    private var moveY = 0f

    /** Se ve la foto sin tocar. */
    var original = false
        set(value) { field = value; invalidate() }

    fun show(bitmap: Bitmap?) {
        photo = bitmap
        patches = emptyList()
        original = false
        zoom = 1f
        moveX = 0f
        moveY = 0f
        invalidate()
    }

    /** Tamaño de letra de cada traducción, para las pruebas. */
    val sizes get() = patches.map { it.layout.paint.textSize }

    fun translate(done: List<Pair<Paragraph, String>>) {
        val bitmap = photo ?: return
        // Renglones de casi la misma altura llevan la misma letra: medirlos nunca sale exacto.
        val letters = done.associate { (p, _) ->
            p to done.map { it.first.letter }.filter { it / p.letter in 0.8f..1.25f }.sorted().let { it[it.size / 2] }
        }
        // Los que no han cambiado se conservan: la traducción llega poco a poco.
        patches = done.map { (paragraph, text) ->
            patches.firstOrNull { it.paragraph === paragraph && it.layout.text.toString() == text } ?: patch(bitmap, paragraph, text, letters.getValue(paragraph))
        }
        invalidate()
    }

    private fun patch(bitmap: Bitmap, paragraph: Paragraph, text: String, letter: Float): Patch {
        val (back, ink) = colors(bitmap, paragraph)
        val (from, to) = sides(bitmap, paragraph, back)
        val left = if (paragraph.centered) paragraph.left else minOf(paragraph.left, from + paragraph.lineHeight * 0.12f)
        // Un renglón sin rabitos mide menos, pero la traducción puede llevarlos.
        val high = paragraph.bottom - paragraph.top + maxOf(0f, letter - paragraph.lineHeight)
        val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { color = ink; typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL) }
        val words = text.split(' ')
        fun layout(width: Int): StaticLayout {
            var size = letter * 0.9f
            while (true) {
                paint.textSize = size
                val layout = StaticLayout.Builder.obtain(text, 0, text.length, TextPaint(paint), width).setIncludePad(false)
                    .setAlignment(if (paragraph.centered) Layout.Alignment.ALIGN_CENTER else Layout.Alignment.ALIGN_NORMAL).build()
                val fits = layout.height <= high * 1.05f && words.all { paint.measureText(it) <= width }
                if (fits || size < letter * 0.35f) return layout
                size *= 0.94f
            }
        }
        var best = layout((paragraph.right - left).toInt().coerceAtLeast(1))
        // La traducción suele ser más larga: si a la derecha hay sitio limpio, se usa antes que encoger la letra.
        if (!paragraph.centered && best.paint.textSize < letter * 0.88f) {
            val wider = layout((free(bitmap, paragraph, back, to) - left).toInt().coerceAtLeast(1))
            if (wider.paint.textSize > best.paint.textSize) best = wider
        }
        val end = left + (0 until best.lineCount).maxOf { best.getLineMax(it) }
        return Patch(paragraph, best, back, from, if (paragraph.centered) to else maxOf(to, end), left)
    }

    /** Color de la foto en un punto del texto enderezado. */
    private fun pixel(bitmap: Bitmap, p: Paragraph, x: Float, y: Float): Int {
        val turn = Math.toRadians(p.angle.toDouble())
        val realX = (x * cos(turn) - y * sin(turn)).toInt().coerceIn(0, bitmap.width - 1)
        val realY = (x * sin(turn) + y * cos(turn)).toInt().coerceIn(0, bitmap.height - 1)
        return bitmap.getPixel(realX, realY)
    }

    private fun apart(a: Int, b: Int) =
        abs(Color.red(a) - Color.red(b)) + abs(Color.green(a) - Color.green(b)) + abs(Color.blue(a) - Color.blue(b))

    private fun clean(bitmap: Bitmap, p: Paragraph, back: Int, x: Float) =
        p.lines.all { line -> (0..12).all { apart(pixel(bitmap, p, x, line.top + line.height * it / 12), back) < 120 } }

    /** Hasta dónde llega el fondo liso a la derecha del texto. */
    private fun free(bitmap: Bitmap, p: Paragraph, back: Int, start: Float): Float {
        val step = maxOf(1f, p.lineHeight / 25)
        val turn = Math.toRadians(p.angle.toDouble())
        fun inside(x: Float) = listOf(p.top, p.bottom).all { y ->
            x * cos(turn) - y * sin(turn) in 0.0..bitmap.width - 1.0 && x * sin(turn) + y * cos(turn) in 0.0..bitmap.height - 1.0
        }
        var x = start
        while (x < start + (p.right - p.left) && inside(x) && clean(bitmap, p, back, x)) x += step
        return maxOf(start, x - p.lineHeight * 0.4f) // sin pegarse a lo que haya al lado
    }

    /** El lector a veces deja fuera parte de la primera o la última letra: se tapa hasta llegar a un hueco limpio. */
    private fun sides(bitmap: Bitmap, p: Paragraph, back: Int): Pair<Float, Float> {
        val step = maxOf(1f, p.lineHeight / 25)
        fun edge(start: Float, direction: Int): Float {
            var x = start
            var free = 0
            while (abs(x - start) < p.lineHeight) {
                free = if (clean(bitmap, p, back, x)) free + 1 else 0
                if (free >= 3) return x
                x += step * direction
            }
            return start // no es un fondo liso: mejor no tapar de más
        }
        return edge(p.left, -1) to edge(p.right, 1)
    }

    /** Color del fondo y de las letras, sacados de la foto. */
    private fun colors(bitmap: Bitmap, p: Paragraph): Pair<Int, Int> {
        fun at(x: Float, y: Float) = pixel(bitmap, p, x, y)
        fun light(color: Int) = Color.red(color) * 0.299 + Color.green(color) * 0.587 + Color.blue(color) * 0.114
        val out = p.lineHeight * 0.12f
        val edge = (0..20).flatMap { i ->
            val x = p.left + (p.right - p.left) * i / 20
            listOf(at(x, p.top - out), at(x, p.bottom + out))
        }
        val back = edge.sortedBy(::light)[edge.size / 2] or (0xFF shl 24)
        fun far(color: Int) = apart(color, back)
        val inside = p.lines.flatMap { line ->
            (0 until 60).flatMap { i -> (1..5).map { j -> at(line.left + line.width * (i + 0.5f) / 60, line.top + line.height * j / 6) } }
        }
        val most = inside.maxOf(::far)
        val letters = inside.filter { far(it) >= most * 0.7 }
        val ink = Color.rgb(letters.map(Color::red).average().toInt(), letters.map(Color::green).average().toInt(), letters.map(Color::blue).average().toInt())
        // Si se confunde con el fondo, blanco o negro: lo importante es poder leerlo.
        return back to if (abs(light(ink) - light(back)) > 90) ink else if (light(back) > 140) Color.BLACK else Color.WHITE
    }

    override fun onDraw(canvas: Canvas) {
        val bitmap = photo ?: return
        val fit = minOf(width.toFloat() / bitmap.width, height.toFloat() / bitmap.height)
        val scale = fit * zoom
        // No se puede arrastrar fuera de la vista.
        val spareX = maxOf(0f, (bitmap.width * scale - width) / 2)
        val spareY = maxOf(0f, (bitmap.height * scale - height) / 2)
        moveX = moveX.coerceIn(-spareX, spareX)
        moveY = moveY.coerceIn(-spareY, spareY)
        place.setScale(scale, scale)
        place.postTranslate((width - bitmap.width * scale) / 2 + moveX, (height - bitmap.height * scale) / 2 + moveY)
        canvas.concat(place)
        canvas.drawBitmap(bitmap, 0f, 0f, smooth)
        if (original) return
        for (patch in patches) {
            val p = patch.paragraph
            val gap = p.lineHeight * 0.12f
            val start = p.top + minOf(0f, (p.bottom - p.top - patch.layout.height) / 2)
            val high = maxOf(p.bottom - p.top, patch.layout.height.toFloat())
            canvas.save()
            canvas.rotate(p.angle)
            smooth.color = patch.back
            canvas.drawRoundRect(patch.from - gap, start - gap, patch.to + gap, start + high + gap, gap, gap, smooth)
            canvas.translate(patch.left, start + (high - patch.layout.height) / 2)
            patch.layout.draw(canvas)
            canvas.restore()
        }
        smooth.color = Color.BLACK
    }

    private val pinch = ScaleGestureDetector(context, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
        override fun onScale(detector: ScaleGestureDetector): Boolean {
            zoomTo(zoom * detector.scaleFactor, detector.focusX, detector.focusY)
            return true
        }
    })
    private val touches = GestureDetector(context, object : GestureDetector.SimpleOnGestureListener() {
        override fun onDown(e: MotionEvent) = true
        override fun onScroll(first: MotionEvent?, e: MotionEvent, x: Float, y: Float): Boolean {
            moveX -= x
            moveY -= y
            invalidate()
            return true
        }
        override fun onDoubleTap(e: MotionEvent): Boolean {
            zoomTo(if (zoom > 1.2f) 1f else 2.5f, e.x, e.y)
            return true
        }
    })

    private fun zoomTo(value: Float, x: Float, y: Float) {
        val next = value.coerceIn(1f, 8f)
        val change = next / zoom
        // Lo que está debajo de los dedos se queda en su sitio.
        moveX = (moveX - (x - width / 2f)) * change + (x - width / 2f)
        moveY = (moveY - (y - height / 2f)) * change + (y - height / 2f)
        zoom = next
        invalidate()
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(event: MotionEvent): Boolean {
        pinch.onTouchEvent(event)
        if (!pinch.isInProgress) touches.onTouchEvent(event)
        return true
    }
}
