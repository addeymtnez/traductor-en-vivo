package app.traductorenvivo

import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.text.Normalizer

/** Parte el texto en los trozos que entiende el modelo (formato .spm de SentencePiece, tipo «unigram»). */
class SentencePiece(file: File) {
    private val scores = HashMap<String, Float>()
    private var longest = 1
    private val unknown: Float

    init {
        val model = ByteBuffer.wrap(file.readBytes()).order(ByteOrder.LITTLE_ENDIAN)
        fields(model, model.limit()) { field, size ->
            if (field == 1) readPiece(model, model.position() + size)
        }
        unknown = scores.values.min() - 10
    }

    private fun readPiece(data: ByteBuffer, end: Int) {
        var piece = ""
        var score = 0f
        var type = 1
        while (data.position() < end) {
            when (varint(data)) {
                10 -> { val bytes = ByteArray(varint(data)); data.get(bytes); piece = String(bytes) }
                21 -> score = data.float
                24 -> type = varint(data)
                else -> error("Modelo de palabras desconocido")
            }
        }
        if (type == 1 || type == 4) {
            scores[piece] = score
            longest = maxOf(longest, piece.length)
        }
    }

    private fun fields(data: ByteBuffer, end: Int, onBytes: (Int, Int) -> Unit) {
        while (data.position() < end) {
            val tag = varint(data)
            when (tag and 7) {
                0 -> varint(data)
                1 -> data.position(data.position() + 8)
                5 -> data.position(data.position() + 4)
                2 -> { val size = varint(data); val next = data.position() + size; onBytes(tag shr 3, size); data.position(next) }
                else -> error("Modelo de palabras dañado")
            }
        }
    }

    private fun varint(data: ByteBuffer): Int {
        var result = 0L
        var shift = 0
        while (true) {
            val byte = data.get().toInt()
            result = result or ((byte and 127).toLong() shl shift)
            if (byte >= 0) return result.toInt()
            shift += 7
        }
    }

    fun encode(text: String): List<String> {
        val clean = Normalizer.normalize(text, Normalizer.Form.NFKC).trim().replace(Regex("\\s+"), "▁")
        if (clean.isEmpty()) return emptyList()
        val s = "▁$clean"
        val best = FloatArray(s.length + 1) { Float.NEGATIVE_INFINITY }
        val from = IntArray(s.length + 1)
        best[0] = 0f
        for (i in s.indices) {
            for (j in i + 1..minOf(s.length, i + longest)) {
                val score = best[i] + (scores[s.substring(i, j)] ?: if (j == i + 1) unknown else continue)
                if (score > best[j]) { best[j] = score; from[j] = i }
            }
        }
        val out = ArrayDeque<String>()
        var end = s.length
        while (end > 0) { out.addFirst(s.substring(from[end], end)); end = from[end] }
        return out
    }
}
