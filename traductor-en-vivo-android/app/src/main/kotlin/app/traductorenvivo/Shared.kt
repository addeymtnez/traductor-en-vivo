package app.traductorenvivo

import android.app.Activity
import android.app.AlertDialog
import android.net.ConnectivityManager

/** Idioma del texto → cómo se explica. Vacío: se reconoce solo. */
val DIRECTIONS = linkedMapOf("" to "Automático (español o inglés)", "es" to "Español → Inglés", "en" to "Inglés → Español")

/** Con datos móviles se pregunta antes de descargar. [missing]: bytes que faltan. */
fun Activity.withDownload(missing: Long, go: () -> Unit) {
    val metered = getSystemService(ConnectivityManager::class.java)!!.isActiveNetworkMetered
    if (missing > 0 && metered) {
        AlertDialog.Builder(this).setTitle("Descargar ${missing / 1_000_000} MB")
            .setMessage("Solo hace falta la primera vez. Ahora mismo usarías tus datos móviles: es mejor con wifi.")
            .setPositiveButton("Descargar ahora") { _, _ -> go() }
            .setNegativeButton("Esperar al wifi", null).show()
    } else go()
}
