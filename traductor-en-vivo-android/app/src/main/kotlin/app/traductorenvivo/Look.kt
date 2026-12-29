package app.traductorenvivo

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.TextView

/** Los mismos colores y piezas que la ventana de Windows. */
object Look {
    val ORANGE = Color.parseColor("#D97757")
    val HEADER = Color.parseColor("#BB5836") // el texto blanco se lee bien encima
    val DARK = Color.parseColor("#B4522F") // naranja con contraste suficiente para texto
    val INK = Color.parseColor("#141413")
    val GRAY = Color.parseColor("#6B6962")
    val LINE = Color.parseColor("#E8E0D8")
    val SOFT = Color.parseColor("#FBEFE9")
    val ERROR = Color.parseColor("#A61B1B")

    fun box(context: Context, fill: Int, line: Int, radius: Int, width: Float = 1f): Drawable = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = context.dp(radius).toFloat()
        setStroke(maxOf(1, context.dp(1) * width.toInt()), line)
    }

    fun touchable(context: Context, shape: Drawable?, light: Boolean = false): Drawable {
        val mask = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = context.dp(8).toFloat() }
        return RippleDrawable(ColorStateList.valueOf(if (light) 0x50FFFFFF else 0x30B4522F), shape, mask)
    }
}

fun Context.dp(value: Int) = TypedValue.applyDimension(
    TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

fun Context.label(text: String, size: Float, color: Int, bold: Boolean = false) = TextView(this).apply {
    this.text = text
    textSize = size
    setTextColor(color)
    if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
}

fun Context.button(text: String, size: Float, action: () -> Unit) = label(text, size, Look.DARK, bold = true).apply {
    gravity = Gravity.CENTER
    minHeight = dp(44)
    setPadding(dp(8), dp(6), dp(8), dp(6))
    isClickable = true
    isFocusable = true
    accessibilityDelegate = object : View.AccessibilityDelegate() {
        override fun onInitializeAccessibilityNodeInfo(host: View, info: android.view.accessibility.AccessibilityNodeInfo) {
            super.onInitializeAccessibilityNodeInfo(host, info)
            info.className = android.widget.Button::class.java.name
        }
    }
    setOnClickListener { action() }
}

/** Botón con borde naranja; relleno cuando está elegido. */
fun TextView.paintButton(chosen: Boolean) {
    isSelected = chosen
    setTextColor(when { !isEnabled -> Look.GRAY; chosen -> Color.WHITE; else -> Look.DARK })
    val line = if (!isEnabled) Look.LINE else if (chosen) Look.DARK else Look.ORANGE
    background = Look.touchable(context, Look.box(context, if (chosen) Look.DARK else Color.WHITE, line, 8))
}

/** Selector con flecha, como los de Windows. */
class DeviceBox(context: Context, description: String, action: (DeviceBox) -> Unit) : TextView(context) {
    init {
        contentDescription = description
        textSize = 14f
        setTextColor(Look.INK)
        setSingleLine()
        ellipsize = TextUtils.TruncateAt.END
        gravity = Gravity.CENTER_VERTICAL
        minHeight = context.dp(44)
        setPadding(context.dp(12), 0, context.dp(34), 0)
        background = Look.touchable(context, Look.box(context, Color.WHITE, Look.LINE, 8))
        setOnClickListener { action(this) }
    }

    private val arrow = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Look.DARK
        style = Paint.Style.STROKE
        strokeWidth = context.dp(2).toFloat()
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }

    fun show(value: String) {
        text = value
        stateDescriptionCompat(value)
    }

    private fun stateDescriptionCompat(value: String) {
        if (android.os.Build.VERSION.SDK_INT >= 30) stateDescription = value
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val unit = context.dp(4).toFloat()
        val x = scrollX + width - context.dp(18).toFloat()
        val y = height / 2f
        canvas.drawPath(Path().apply { moveTo(x - unit, y - unit / 2); lineTo(x, y + unit / 2); lineTo(x + unit, y - unit / 2) }, arrow)
    }
}

/** Barra de volumen: muestra que de verdad entra o sale sonido. */
class LevelBar(context: Context) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var level = 0f

    fun set(value: Float) {
        var next = maxOf(value.coerceAtMost(1f), level * 0.8f) // baja con suavidad
        if (next < 0.01f) next = 0f
        if (next != level) { level = next; invalidate() }
    }

    override fun onDraw(canvas: Canvas) {
        val radius = height / 2f
        paint.color = Look.LINE
        canvas.drawRoundRect(0f, 0f, width.toFloat(), height.toFloat(), radius, radius, paint)
        if (level > 0) {
            paint.color = Look.ORANGE
            canvas.drawRoundRect(0f, 0f, maxOf(height.toFloat(), width * level), height.toFloat(), radius, radius, paint)
        }
    }
}
