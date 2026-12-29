package app.traductorenvivo

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.drawable.Icon
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.IBinder

/** Mantiene la traducción en marcha mientras usas otras apps. Android exige mostrar una notificación. */
class ListenService : Service() {
    private val controller get() = (application as App).controller

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            START -> {
                @Suppress("DEPRECATION")
                val permission = intent.getParcelableExtra<Intent>(PERMISSION)
                val type = if (controller.usesSystem) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
                    else if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
                try {
                    startForeground(1, notification(), type)
                    controller.onState = ::update
                    controller.start(permission?.let {
                        getSystemService(MediaProjectionManager::class.java)!!.getMediaProjection(Activity.RESULT_OK, it)
                    })
                } catch (e: RuntimeException) {
                    controller.notice("Android no permitió escuchar (${e.message}). Abre la app y pulsa Iniciar.")
                }
                if (!controller.running) stopSelf()
            }
            TOGGLE -> if (controller.running) controller.stop() else controller.start()
            else -> stopSelf()
        }
        return START_NOT_STICKY
    }

    /** Al quitar la app de «recientes» se cierra del todo. */
    override fun onTaskRemoved(intent: Intent?) = stopSelf()

    override fun onDestroy() {
        controller.onState = {}
        controller.shutdown()
        super.onDestroy()
    }

    private fun update() = getSystemService(NotificationManager::class.java)!!.notify(1, notification())

    private fun notification(): Notification {
        val manager = getSystemService(NotificationManager::class.java)!!
        manager.createNotificationChannel(
            NotificationChannel("traduccion", "Traducción en marcha", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val icon = Icon.createWithResource(this, R.drawable.ic_notification)
        return Notification.Builder(this, "traduccion").setSmallIcon(icon).setColor(Look.HEADER)
            .setContentTitle("Traductor en vivo").setContentText(if (controller.running) "Escuchando" else "En pausa")
            .setContentIntent(open).setOngoing(true).setOnlyAlertOnce(true)
            .addAction(Notification.Action.Builder(icon, if (controller.running) "Pausar" else "Continuar", toggle(this)).build())
            .addAction(Notification.Action.Builder(icon, "Cerrar", action(this, CLOSE)).build())
            .build()
    }

    companion object {
        private const val START = "iniciar"
        private const val TOGGLE = "alternar"
        private const val CLOSE = "cerrar"
        private const val PERMISSION = "permiso"

        fun start(context: Context, permission: Intent?) {
            context.startForegroundService(
                Intent(context, ListenService::class.java).setAction(START).putExtra(PERMISSION, permission))
        }

        fun close(context: Context) { context.stopService(Intent(context, ListenService::class.java)) }

        fun toggle(context: Context) = action(context, TOGGLE)

        private fun action(context: Context, name: String): PendingIntent = PendingIntent.getService(
            context, 0, Intent(context, ListenService::class.java).setAction(name), PendingIntent.FLAG_IMMUTABLE)
    }
}
