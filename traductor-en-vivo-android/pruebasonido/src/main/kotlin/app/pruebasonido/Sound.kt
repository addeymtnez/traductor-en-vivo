package app.pruebasonido

import android.app.Activity
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.MediaPlayer
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.io.File
import java.util.Locale

class Sound : Activity() {
    private lateinit var tts: TextToSpeech
    private var player: MediaPlayer? = null // sin guardarlo, Android lo cierra a mitad

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        val file = File(cacheDir, "voz.wav")
        tts = TextToSpeech(this) {
            tts.language = Locale.US
            tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(id: String) = Unit
                override fun onDone(id: String) {
                    // Igual que una app de vídeos: pide el sonido, y así Android puede bajarle el volumen.
                    val movie = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_MOVIE).build()
                    getSystemService(AudioManager::class.java)!!.requestAudioFocus(
                        AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN).setAudioAttributes(movie).build())
                    player = MediaPlayer().apply { setAudioAttributes(movie); setDataSource(file.path); prepare(); isLooping = true; start() }
                }
                @Deprecated("Deprecated in Java")
                override fun onError(id: String) = Unit
            })
            tts.synthesizeToFile("The children are playing in the garden. We are going to have dinner at eight.", Bundle(), file, "a")
        }
    }
}
