package app.traductorenvivo

import android.content.Context
import android.content.SharedPreferences
import kotlin.properties.ReadWriteProperty
import kotlin.reflect.KProperty

/** Ajustes de la app. Se guardan solos. */
class Settings(context: Context) {
    private val store: SharedPreferences = context.getSharedPreferences("ajustes", Context.MODE_PRIVATE)

    var system by flag(false) // falso: micrófono
    var conversation by flag(false)
    var writing by flag(false) // traducir texto escrito
    var direction by text("") // idioma de lo que escribes; vacío: se reconoce solo
    var photoDirection by text("") // lo mismo, para las fotos
    var microphone by text("") // vacío: el que use Android
    var showOriginal by flag(true)
    var keepTranscript by flag(false) // apagado: guardar lo que dicen otros requiere su permiso
    var muteWhileSpeaking by flag(true)
    var lowerVideo by flag(true) // baja el vídeo mientras habla la voz
    var fontSize by number(24)
    var voiceSpeed by number(2)
    var language by text("es") // idioma en el que quieres oír y leer la traducción
    private var speakSpanish by flag(true) // estos dos nombres vienen de cuando había una salida por idioma
    private var spanishOutput by text("")

    private var spanishVoice by text("")
    private var englishVoice by text("")

    /** Voz elegida para ese idioma. Vacío: la que decida la app. */
    fun voice(language: String): String = if (language == "es") spanishVoice else englishVoice
    fun setVoice(language: String, name: String) { if (language == "es") spanishVoice = name else englishVoice = name }

    /** Por dónde se oye la voz: null es «sin voz» y vacío, la que use Android. */
    var output: String?
        get() = spanishOutput.takeIf { speakSpanish }
        set(value) { speakSpanish = value != null; value?.let { spanishOutput = it } }

    private fun flag(default: Boolean) = Saved(default, store::getBoolean) { k, v -> putBoolean(k, v) }
    private fun number(default: Int) = Saved(default, store::getInt) { k, v -> putInt(k, v) }
    private fun text(default: String) = Saved(default, { k, d -> store.getString(k, d) ?: d }) { k, v -> putString(k, v) }

    private inner class Saved<T>(
        val default: T, val read: (String, T) -> T, val write: SharedPreferences.Editor.(String, T) -> Unit,
    ) : ReadWriteProperty<Settings, T> {
        override fun getValue(thisRef: Settings, property: KProperty<*>): T = read(property.name, default)
        override fun setValue(thisRef: Settings, property: KProperty<*>, value: T) =
            store.edit().apply { write(property.name, value) }.apply()
    }
}
