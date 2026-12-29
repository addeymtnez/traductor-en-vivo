package app.traductorenvivo

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import org.json.JSONObject
import java.io.File
import java.nio.FloatBuffer
import java.nio.LongBuffer
import kotlin.math.ln
import kotlin.math.exp

/** Opus-MT (Universidad de Helsinki) en un solo sentido. Todo ocurre dentro del teléfono. */
class Translator(folder: File, private val source: String, threads: Int = 4) : AutoCloseable {
    private val env = OrtEnvironment.getEnvironment()
    private val options = OrtSession.SessionOptions().apply { setIntraOpNumThreads(threads) }
    private val encoder = env.createSession(File(folder, "encoder_model.onnx").path, options)
    private val decoder = env.createSession(File(folder, "decoder_model_merged.onnx").path, options)
    private val pieces = SentencePiece(File(folder, "source.spm"))
    private val ids: Map<String, Int>
    private val names: Array<String>
    private val pastNames = decoder.inputNames.filter { it.startsWith("past_key_values") }

    init {
        val vocabulary = JSONObject(File(folder, "vocab.json").readText())
        ids = HashMap<String, Int>().apply { vocabulary.keys().forEach { put(it, vocabulary.getInt(it)) } }
        names = Array(ids.size) { "" }
        ids.forEach { (piece, id) -> names[id] = piece }
    }

    /** Lo provisional se traduce más deprisa; lo terminado, con más cuidado. */
    fun translate(text: String, final: Boolean): String =
        splitSentences(withoutFillers(text, source)).joinToString(" ") { sentence ->
            Phrases.lookup(sentence, source)
                ?: tidy(decode(search(encode(sentence), if (final) BEAM else 1)), sentence)
        }

    /** Una frase escrita: se traduce tal cual, sin quitarle muletillas. */
    fun written(sentence: String): String =
        (Phrases.lookup(sentence, source) ?: tidy(decode(search(encode(sentence), BEAM)), sentence))
            .replace(Regex("(?<=\\w) '(?=(?:t|s|m|d|re|ll|ve)\\b)"), "'") // «can 't»

    private fun encode(sentence: String): LongArray {
        val unknown = ids.getValue("<unk>")
        return (pieces.encode(sentence).take(MAX_INPUT).map { (ids[it] ?: unknown).toLong() } + END.toLong()).toLongArray()
    }

    private fun decode(tokens: IntArray) =
        tokens.joinToString("") { names[it] }.replace("<unk>", "").replace('▁', ' ').trim()

    private class Beam(val tokens: IntArray, val score: Double)

    /** Busca la mejor traducción siguiendo [width] caminos a la vez. */
    private fun search(input: LongArray, width: Int): IntArray {
        val length = input.size.toLong()
        val inputs = LongArray(input.size * width) { input[it % input.size] }
        val shape = longArrayOf(width.toLong(), length)
        val limit = 20 + 2 * input.size // por si se queda repitiendo
        val open = mutableListOf<AutoCloseable>()
        try {
            val ones = longs(LongArray(inputs.size) { 1 }, shape).also { open += it }
            val encoded = encoder.run(mapOf("input_ids" to longs(inputs, shape).also { open += it }, "attention_mask" to ones))
                .also { open += it }
            val hidden = encoded[0] as OnnxTensor
            val yes = OnnxTensor.createTensor(env, booleanArrayOf(true)).also { open += it }
            val no = OnnxTensor.createTensor(env, booleanArrayOf(false)).also { open += it }
            var past: Map<String, OnnxTensor> = pastNames.associateWith {
                OnnxTensor.createTensor(env, FloatBuffer.allocate(0), longArrayOf(width.toLong(), HEADS, 0, HEAD_SIZE))
            }.also { open += it.values }
            var beams = List(width) { Beam(IntArray(0), if (it == 0) 0.0 else Double.NEGATIVE_INFINITY) }
            var finished: Beam? = null
            for (step in 0 until limit) {
                val last = LongArray(width) { (beams[it].tokens.lastOrNull() ?: START).toLong() }
                val tokens = longs(last, longArrayOf(width.toLong(), 1)).also { open += it }
                val result = decoder.run(past + mapOf(
                    "encoder_attention_mask" to ones, "input_ids" to tokens,
                    "encoder_hidden_states" to hidden, "use_cache_branch" to if (step == 0) no else yes,
                )).also { open += it }
                val logits = (result.get("logits").get() as OnnxTensor).floatBuffer
                val next = best(logits, beams, width)
                val order = mutableListOf<Int>()
                val alive = mutableListOf<Beam>()
                for ((rank, choice) in next.withIndex()) {
                    val (from, token, score) = choice
                    if (token == END) {
                        if (rank >= width) continue
                        val done = Beam(beams[from].tokens, score / (step + 1))
                        if (done.score > (finished?.score ?: Double.NEGATIVE_INFINITY)) finished = done
                    } else if (alive.size < width) {
                        alive += Beam(beams[from].tokens + token, score)
                        order += from
                    }
                }
                val enough = finished
                if (enough != null && (width == 1 || alive.all { it.score / (step + 2) <= enough.score })) break
                beams = alive
                past = pastNames.associateWith { name ->
                    val isEncoder = ".encoder." in name
                    if (isEncoder && step > 0) past.getValue(name) // no cambia de una palabra a otra
                    else {
                        val value = result.get(name.replace("past_key_values", "present")).get() as OnnxTensor
                        if (isEncoder || order == List(width) { it }) value else reorder(value, order).also { open += it }
                    }
                }
            }
            return (finished ?: beams.first()).tokens
        } finally {
            open.asReversed().forEach { it.close() }
        }
    }

    /** Las 2×[width] mejores continuaciones: así siempre quedan bastantes aunque algunas terminen la frase. */
    private fun best(logits: FloatBuffer, beams: List<Beam>, width: Int): List<Triple<Int, Int, Double>> {
        val size = logits.remaining() / width
        val row = FloatArray(size)
        val out = mutableListOf<Triple<Int, Int, Double>>()
        for (b in 0 until width) {
            logits.get(row)
            if (beams[b].score == Double.NEGATIVE_INFINITY) continue
            row[START] = Float.NEGATIVE_INFINITY // símbolo de relleno: nunca es una palabra
            val top = IntArray(2 * width) { -1 }
            var max = Float.NEGATIVE_INFINITY
            for (token in 0 until size) {
                val value = row[token]
                if (value > max) max = value
                var place = top.size
                while (place > 0 && (top[place - 1] < 0 || value > row[top[place - 1]])) place--
                if (place < top.size) {
                    top.copyInto(top, place + 1, place, top.size - 1)
                    top[place] = token
                }
            }
            var sum = 0.0
            for (value in row) sum += exp((value - max).toDouble())
            val total = max + ln(sum)
            for (token in top) out += Triple(b, token, beams[b].score + row[token] - total)
        }
        return out.sortedByDescending { it.third }.take(2 * width)
    }

    private fun reorder(value: OnnxTensor, order: List<Int>): OnnxTensor {
        val source = value.floatBuffer
        val size = source.remaining() / order.size
        val all = FloatArray(source.remaining()).also { source.get(it) }
        val out = FloatArray(all.size)
        order.forEachIndexed { to, from -> all.copyInto(out, to * size, from * size, (from + 1) * size) }
        return OnnxTensor.createTensor(env, FloatBuffer.wrap(out), value.info.shape)
    }

    private fun longs(values: LongArray, shape: LongArray) = OnnxTensor.createTensor(env, LongBuffer.wrap(values), shape)

    override fun close() {
        encoder.close()
        decoder.close()
        options.close()
    }

    private companion object {
        const val START = 65000
        const val END = 0
        const val BEAM = 4
        const val HEADS = 8L
        const val HEAD_SIZE = 64L
        const val MAX_INPUT = 200
    }
}
