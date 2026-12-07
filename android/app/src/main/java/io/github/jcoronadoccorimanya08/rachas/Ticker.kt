package io.github.jcoronadoccorimanya08.rachas

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import java.time.ZonedDateTime

/**
 * Relojes de la app, sin internet: los widgets cambian de día a medianoche y a las 21:00 muestran el borde si falta
 * marcar. Hasta la 3.13 también lanzaba el recordatorio de las 22:30; desde la 3.14 (pedido de la persona) lo reemplaza
 * el aviso «Cierre de la noche» de las 22:00 (Avisos.kt), que trae lo mismo: lo que falta anotar en cada app.
 */
object Ticker {
    private const val ACTION_TICK = "io.github.jcoronadoccorimanya08.rachas.TICK"

    /** El recordatorio de las 22:30 de la 3.13: solo para cancelar la alarma que haya quedado programada. */
    private const val ACTION_OLD_REMINDER = "io.github.jcoronadoccorimanya08.rachas.REMINDER"
    private const val OLD_REMINDER_CHANNEL = "recordatorio"

    fun scheduleAll(context: Context) {
        val am = context.getSystemService(AlarmManager::class.java) ?: return
        val now = ZonedDateTime.now(LA_PAZ)
        try {
            val tick = pending(context, ACTION_TICK, 20)
            if (Widgets.hasAny(context)) am.setAndAllowWhileIdle(AlarmManager.RTC, nextTick(now).toInstant().toEpochMilli(), tick)
            else am.cancel(tick)
            am.cancel(pending(context, ACTION_OLD_REMINDER, 21))
        } catch (_: SecurityException) {
            // Sin permiso de alarmas exactas: el widget igual se actualiza al abrir la app.
        }
        context.getSystemService(NotificationManager::class.java)?.deleteNotificationChannel(OLD_REMINDER_CHANNEL)
        // Mañana, cierre de la noche, a la cama y pagos.
        Avisos.scheduleAll(context)
    }

    /** Próximo cambio del widget: hoy a las 21:00 o, si ya pasó, a medianoche. */
    fun nextTick(now: ZonedDateTime): ZonedDateTime {
        val evening = now.toLocalDate().atTime(WidgetRenderer.EVENING_HOUR, 0).atZone(LA_PAZ)
        return if (now.isBefore(evening)) evening else now.toLocalDate().plusDays(1).atStartOfDay(LA_PAZ).plusSeconds(30)
    }

    private fun pending(context: Context, action: String, code: Int): PendingIntent =
        PendingIntent.getBroadcast(
            context, code, Intent(context, TickReceiver::class.java).setAction(action),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
}

/** Despierta a los widgets. También al reiniciar el teléfono o al actualizar la app. */
class TickReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        // 3.14: Mi Diario ya no está en Rachas; lo que había guardado de él se borra.
        if (intent.action == Intent.ACTION_MY_PACKAGE_REPLACED || intent.action == Intent.ACTION_BOOT_COMPLETED) WidgetStore.forget(context, "midiario")
        ValQWidget.updateAll(context)
        BitacoraWidget.updateAll(context)
        BilleFlashWidget.updateAll(context)
        FocusWidget.updateAll(context)
        TodoWidget.updateAll(context)
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) FocusAlarm.restore(context)
        Ticker.scheduleAll(context)
    }
}

/** ¿Se pueden mostrar avisos? (Android 13 en adelante pide permiso.) */
object Reminder {
    fun allowed(context: Context): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
}

/**
 * Lo que falta anotar hoy en cada app, para el «Cierre de la noche» (antes, el recordatorio de las 22:30).
 * Sin nombres de hábitos: solo porcentajes y cuántos faltan.
 */
object NightCheck {
    /** text: una línea por app; pending: las apps que todavía tienen algo por anotar (para sus botones). */
    data class Message(val text: String, val pending: List<String>)

    /** Null si no hay nada que anotar (o ninguna app está en su ciclo). */
    fun compose(vq: Shown, bt: Shown, bf: Shown? = null): Message? {
        val vqOff = vq.mode == Mode.BEFORE || vq.mode == Mode.FINISHED
        val btOff = bt.mode == Mode.BEFORE || bt.mode == Mode.FINISHED
        // BilleFlash solo cuenta si ya lo usas (mandó algo al widget).
        val bfOn = bf != null && bf.mode == Mode.ACTIVE
        val bfDone = bfOn && bf!!.frame?.closedPct != null
        val vqDone = vq.mode == Mode.ACTIVE && vq.frame?.left == 0
        val btDone = bt.mode == Mode.ACTIVE && bt.frame?.todayDone == true
        if ((vqDone || vqOff) && (btDone || btOff) && (!bfOn || bfDone)) return null
        val lines = ArrayList<String>()
        val pending = ArrayList<String>()
        if (!vqOff) lines.add(valqLine(vq))
        if (!vqOff && !vqDone) pending.add("valq")
        if (!btOff) lines.add(if (btDone) "Bitácora: lista ✓" else "Bitácora: marca tu día.")
        if (!btOff && !btDone) pending.add("bitacora")
        if (bfOn) lines.add(if (bfDone) "BilleFlash: día cerrado ✓" else "BilleFlash: anota tus gastos y cierra tu día.")
        if (bfOn && !bfDone) pending.add("billeflash")
        return Message(lines.joinToString("\n"), pending)
    }

    private fun valqLine(vq: Shown): String {
        val f = vq.frame
        if (vq.mode != Mode.ACTIVE || f == null) return "Val Q: marca tu lista."
        if (f.left == 0) return "Val Q: todo anotado ✓"
        if (f.todayWon) return "Val Q: día ganado ✓ Anota lo que falta."
        return when (val n = f.need) {
            null -> "Val Q: vas ${f.todayPct} %. Anota lo que hiciste hoy."
            1 -> "Val Q: vas ${f.todayPct} %. Te falta 1 hábito para ganar el día."
            else -> "Val Q: vas ${f.todayPct} %. Te faltan $n hábitos para ganar el día."
        }
    }
}
