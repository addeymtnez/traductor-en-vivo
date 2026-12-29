package app.traductorenvivo

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import java.io.IOException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Guarda la conversación en Documentos. Escribe frase a frase para no perder nada si la app se cierra. */
class Transcript(private val context: Context) {
    private var file: Uri? = null

    /** Lo siguiente irá a un archivo nuevo. */
    fun next() { file = null }

    fun add(subtitle: Subtitle) {
        val now = Date()
        val target = file ?: create(now).also { file = it }
        val lines = listOf("EN: ${subtitle.english}", "ES: ${subtitle.spanish}")
        val text = "[${format("HH:mm:ss", now)}]\n" +
            (if (subtitle.source == "es") lines.reversed() else lines).joinToString("\n") + "\n\n"
        val out = context.contentResolver.openOutputStream(target, "wa") ?: throw IOException("no se pudo abrir el archivo")
        out.use { it.write(text.toByteArray()) }
    }

    private fun create(now: Date): Uri {
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, "Traducción ${format("yyyy-MM-dd HH-mm-ss", now)}.txt")
            put(MediaStore.MediaColumns.MIME_TYPE, "text/plain")
            put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_DOCUMENTS}/$FOLDER")
        }
        return context.contentResolver.insert(MediaStore.Files.getContentUri("external"), values)
            ?: throw IOException("no se pudo crear el archivo")
    }

    private fun format(pattern: String, date: Date) = SimpleDateFormat(pattern, Locale.ROOT).format(date)

    companion object { const val FOLDER = "Traductor en vivo" }
}
