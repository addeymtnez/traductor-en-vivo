package app.traductorenvivo

import kotlin.math.abs
import kotlin.math.pow

/** Velocidad de la voz. Si se atrasa acelera poco y de a un paso, para que no se note. */
class Pace {
    private var extra = 0

    fun next(base: Int, behind: Double): Int {
        val target = BEHIND.count { behind > it }
        extra += target.compareTo(extra)
        return base + extra
    }

    companion object {
        private val BEHIND = listOf(3.0, 6.0) // segundos pendientes de oír

        /** Cada paso es un 12 % más rápido, como en Windows. */
        fun rate(speed: Int): Float = 1.116.pow(speed - 1).toFloat()
    }
}

/** El sintetizador añade silencio alrededor de cada frase; sin quitarlo, la voz va a trompicones. */
fun trimSilence(samples: ShortArray, rate: Int): ShortArray {
    val first = samples.indexOfFirst { abs(it.toInt()) > 200 }
    if (first < 0) return ShortArray(0)
    val last = samples.indexOfLast { abs(it.toInt()) > 200 }
    val margin = rate / 25
    return samples.copyOfRange(maxOf(0, first - margin), minOf(samples.size, last + margin))
}
