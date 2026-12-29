package app.traductorenvivo

import android.content.Context
import android.graphics.Color
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Cara a cara: la mitad de arriba está girada para que la otra persona lea en su idioma; la de abajo es la tuya. */
class FaceView(context: Context, onStart: () -> Unit, onClose: () -> Unit) : LinearLayout(context) {
    private class Half(val scroll: ScrollView, val list: LinearLayout)

    private val halves = listOf(half(), half())
    private val status = context.label("", 13f, Color.WHITE).apply { gravity = Gravity.CENTER; maxLines = 3 }
    private val start = barButton("Iniciar", onStart)

    init {
        orientation = VERTICAL
        setBackgroundColor(Color.WHITE)
        isClickable = true // los toques no pasan a la pantalla de detrás
        halves[0].scroll.rotation = 180f
        addView(halves[0].scroll, LayoutParams(MATCH_PARENT, 0, 1f))
        addView(LinearLayout(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Look.HEADER)
            addView(barButton("Salir", onClose))
            addView(status, LayoutParams(0, WRAP_CONTENT, 1f))
            addView(start)
        }, LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        addView(halves[1].scroll, LayoutParams(MATCH_PARENT, 0, 1f))
    }

    private fun barButton(text: String, action: () -> Unit) = context.button(text, 15f, action).apply {
        setTextColor(Color.WHITE)
        minWidth = context.dp(88)
        minHeight = context.dp(52)
        background = Look.touchable(context, null, light = true)
    }

    private fun half(): Half {
        val gap = context.dp(16)
        val list = LinearLayout(context).apply { orientation = VERTICAL; setPadding(gap, gap, gap, gap) }
        val scroll = ScrollView(context).apply { defaultFocusHighlightEnabled = false; addView(list) }
        return Half(scroll, list)
    }

    fun showState(running: Boolean, message: String) {
        start.text = if (running) "Pausar" else "Iniciar"
        status.text = message
    }

    /** [mine]: tu idioma, el de la mitad de abajo. */
    fun showSubtitles(rows: List<Subtitle>, size: Float, mine: String) = halves.forEachIndexed { at, half ->
        val language = if (at == 1) mine else if (mine == "es") "en" else "es"
        val atEnd = !half.scroll.canScrollVertically(1)
        val shown = rows.takeLast(ROWS)
        val count = maxOf(1, shown.size)
        while (half.list.childCount > count) half.list.removeViewAt(0)
        while (half.list.childCount < count) half.list.addView(context.label("", size, Look.INK).apply {
            setPadding(0, 0, 0, context.dp(10))
        })
        if (shown.isEmpty()) (half.list.getChildAt(0) as TextView).apply {
            text = if (language == "en") "Speak in English, one person at a time. You will read the translation here."
                else "Habla en español, por turnos. Aquí leerás la traducción."
            textSize = 18f
            gravity = Gravity.START
            setTextColor(Look.GRAY)
        }
        shown.forEachIndexed { i, subtitle ->
            val own = subtitle.source == language // lo que dijo quien lee va pequeño, a la derecha
            (half.list.getChildAt(i) as TextView).apply {
                text = if (language == "en") subtitle.english else subtitle.spanish
                textSize = if (own) maxOf(14f, size * 0.65f) else size
                gravity = if (own) Gravity.END else Gravity.START
                setTextColor(if (own) Look.GRAY else if (subtitle.final) Look.INK else Look.DARK)
            }
        }
        if (atEnd) half.scroll.post { half.scroll.fullScroll(View.FOCUS_DOWN) }
    }

    private companion object { const val ROWS = 30 }
}
