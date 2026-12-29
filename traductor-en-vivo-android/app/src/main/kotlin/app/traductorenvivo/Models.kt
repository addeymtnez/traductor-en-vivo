package app.traductorenvivo

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/** Archivos que la app descarga una sola vez. Se comprueba que lleguen enteros y sin cambios. */
object Models {
    private class Item(val name: String, val size: Long, val sha256: String)
    private class Pack(val folder: String, val repo: String, val revision: String, val items: List<Item>)

    private val PACKS = listOf(
        Pack("voz-en", "csukuangfj/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06", "572aaf4e2e0c603c3fc2a574d096e755a178faa1", listOf(
            Item("encoder.onnx", 70092599, "d4881c57449d581e0770fd53fa66c2fdc6cd167d92ece7c715e603defc96d9d4"),
            Item("decoder.onnx", 617488, "455ba38466fce8d5a57e7db68a323b684079ca4d9e1dd93a740d9b2429aae3b1"),
            Item("joiner.onnx", 336817, "d406f616736350e2a7df3e39398b78eb2fc1a2ca6973a19d3853fa3227e25b52"),
            Item("tokens.txt", 6310, "396dbeb5f4858875690716084f54e90d339679d0ba3e6b5b584f3d7589254d2d"),
        )),
        Pack("voz-es", "csukuangfj/sherpa-onnx-streaming-zipformer-es-kroko-2025-08-06", "20cf7a4921613397841d31168796cade5b866585", listOf(
            Item("encoder.onnx", 154878102, "2d9f5ef87d1a5257f8a6687e21501c56f3aa2fcbfcfab9364dcc4ce4e06ae81b"),
            Item("decoder.onnx", 617488, "d4ce176b94b25f7acc88717bc3f704fcf5d6e131aaac2e0cabab3885541181ee"),
            Item("joiner.onnx", 336817, "dae35df88d676e320fcdb99217328e66dcf722bf11b0f2459e14ddb5b982ded5"),
            Item("tokens.txt", 6385, "1be5e0a58e05d06d327df4c6b7b5e4f8aba01da6981eb016fcaceafc6a56680f"),
        )),
        Pack("en-es", "Torick63/opus-mt-en-es-onnx-int8", "015e14b9bb320043fbb2e16c0933108b3b1fb135", listOf(
            Item("encoder_model.onnx", 52859820, "eb3ef19b1f8706d8541c77a1ee81242172652b626a28276314a1c71cc1edefca"),
            Item("decoder_model_merged.onnx", 93679454, "6893fa6cca50a80d3871aaedd682b5469bf70524576cd683591c5542f0ad7f39"),
            Item("source.spm", 801636, "4dd547c24816a335e7b0b2e63376a8f1b3cbfc671eda5ab808dd44fdadaa8791"),
            Item("vocab.json", 1720044, "b074b4cca0036ade5a39ea97faabd534e1015482c480fc2cb02c6481983eb163"),
        )),
        Pack("es-en", "Torick63/opus-mt-es-en-onnx-int8", "c3feffeb58c7f53e104544d9e462963da09c03be", listOf(
            Item("encoder_model.onnx", 52859819, "fffcf3b8f3e0a1eb498952d7f58db7bc325a799909aa8b31f4880c740dca9731"),
            Item("decoder_model_merged.onnx", 93679453, "9bb93fee3fc69049ef45912bb66a2b6c4fe40cd016d5cbf95d7002358dbe04e1"),
            Item("source.spm", 825924, "e236ee6d866b635c0142114f8647f39831f9d92534aa2aad75c942f6a78ad0e3"),
            Item("vocab.json", 1720044, "b074b4cca0036ade5a39ea97faabd534e1015482c480fc2cb02c6481983eb163"),
        )),
        Pack("pausas", "csukuangfj/vad", "fba88cd2e921609e7675c3aaf51e0b9b295da4bc", listOf(
            Item("silero_vad.onnx", 1807522, "a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28"),
        )),
    )

    fun speech(language: String) = "voz-$language"
    fun translation(from: String) = if (from == "en") "en-es" else "es-en"

    /** Lo que hace falta para entender y traducir esos idiomas. */
    fun listening(heard: List<String>) = heard.flatMap { listOf(speech(it), translation(it)) }.toSet() + "pausas"

    /** Lo que hace falta para traducir texto escrito en [source]; sin él, en cualquiera de los dos idiomas. */
    fun writing(source: String?) = (source?.let(::listOf) ?: listOf("es", "en")).map(::translation).toSet()

    private fun needed(folders: Set<String>) = PACKS.filter { it.folder in folders }

    /** Bytes que faltan por descargar. */
    fun missing(root: File, folders: Set<String>): Long =
        needed(folders).sumOf { pack -> pack.items.filter { !File(root, "${pack.folder}/${it.name}").exists() }.sumOf { it.size } }

    /** Descarga lo que falte. [progress] recibe de 0 a 100. Si se corta, la próxima vez sigue donde iba. */
    @Synchronized // dos descargas a la vez estropearían el mismo archivo
    fun download(root: File, folders: Set<String>, cancelled: () -> Boolean, progress: (Int) -> Unit) {
        val total = missing(root, folders)
        var before = 0L
        for (pack in needed(folders)) for (item in pack.items) {
            val target = File(root, "${pack.folder}/${item.name}")
            if (target.exists()) continue
            target.parentFile?.mkdirs()
            val part = File(target.path + ".part")
            fetch(URL("https://huggingface.co/${pack.repo}/resolve/${pack.revision}/${item.name}"), part, item.size, cancelled) {
                progress(((before + it) * 100 / total).toInt())
            }
            if (sha256(part) != item.sha256) {
                part.delete()
                throw IOException("un archivo llegó dañado")
            }
            if (!part.renameTo(target)) throw IOException("no se pudo guardar")
            before += item.size
        }
    }

    private fun fetch(url: URL, part: File, size: Long, cancelled: () -> Boolean, progress: (Long) -> Unit) {
        if (part.length() == size) return
        val connection = url.openConnection() as HttpURLConnection
        connection.connectTimeout = 15_000
        connection.readTimeout = 20_000
        if (part.length() > 0) connection.setRequestProperty("Range", "bytes=${part.length()}-")
        try {
            val resumed = connection.responseCode == HttpURLConnection.HTTP_PARTIAL
            if (!resumed && connection.responseCode != HttpURLConnection.HTTP_OK) {
                part.delete()
                throw IOException("el servidor respondió ${connection.responseCode}")
            }
            var done = if (resumed) part.length() else 0L
            FileOutputStream(part, resumed).use { out ->
                val buffer = ByteArray(1 shl 16)
                connection.inputStream.use { input ->
                    while (true) {
                        if (cancelled()) throw IOException("descarga cancelada")
                        val read = input.read(buffer)
                        if (read < 0) break
                        out.write(buffer, 0, read)
                        done += read
                        progress(done)
                    }
                }
            }
            if (done != size) throw IOException("la descarga se cortó")
        } finally {
            connection.disconnect()
        }
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(1 shl 16)
        file.inputStream().use { input ->
            while (true) {
                val read = input.read(buffer)
                if (read < 0) break
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
