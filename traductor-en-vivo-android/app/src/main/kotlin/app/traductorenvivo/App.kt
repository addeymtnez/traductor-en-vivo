package app.traductorenvivo

import android.app.Application
import android.os.Build
import java.io.File
import java.util.Date

class App : Application() {
    val controller by lazy { Controller(this) }
    val log get() = File(filesDir, "errores.txt")

    override fun onCreate() {
        super.onCreate()
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, error ->
            runCatching {
                if (log.length() > 200_000) log.delete()
                log.appendText("${Date()} · ${Build.MODEL} · Android ${Build.VERSION.RELEASE}\n${error.stackTraceToString()}\n")
            }
            previous?.uncaughtException(thread, error)
        }
    }
}
