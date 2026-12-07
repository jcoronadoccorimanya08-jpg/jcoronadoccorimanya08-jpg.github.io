package io.github.jcoronadoccorimanya08.rachas

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import org.json.JSONObject
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZonedDateTime

/**
 * Avisos del celular (3.13), todos locales y sin internet:
 * - ☀️ Mañana (06:05): suena como alarma y se repite hasta que lo toques (máx. 5 min). Abre Val Q en tu rutina.
 * - 🌙 Cierre de la noche (22:00, desde la 3.14; antes «Rutina de la noche» a las 23:00): tu rutina de la noche y lo
 *   que falta anotar hoy en Val Q, Bitácora y BilleFlash (reemplaza al recordatorio de las 22:30).
 * - 😴 A la cama (23:30).
 * - 💸 La noche antes de un pago fijo (20:00): en la pantalla de bloqueo solo dice «Mañana tienes un pago».
 * Las horas las eliges en Val Q (Ajustes) y los pagos los manda BilleFlash. Ninguno muestra nombres de hábitos, y en
 * la pantalla de bloqueo los de la noche solo dicen «Es hora».
 */
object Avisos {
    const val ACTION_MORNING = "io.github.jcoronadoccorimanya08.rachas.AVISO_MANANA"
    const val ACTION_NIGHT = "io.github.jcoronadoccorimanya08.rachas.AVISO_NOCHE"
    const val ACTION_BED = "io.github.jcoronadoccorimanya08.rachas.AVISO_CAMA"
    const val ACTION_PAY = "io.github.jcoronadoccorimanya08.rachas.AVISO_PAGO"
    const val ACTION_STOP = "io.github.jcoronadoccorimanya08.rachas.AVISO_LISTO"
    private const val PREFS = "avisos"
    private const val CH_MORNING = "manana"
    private const val CH_EVENING = "noche"
    private const val CH_PAY = "pagos"
    private const val ID_MORNING = 605
    private const val ID_NIGHT = 2300
    private const val ID_BED = 2330
    private const val ID_PAY = 2000
    val PAY_TIME: LocalTime = LocalTime.of(20, 0)

    /** Horas de cada aviso (null = apagado). Sin dato de Val Q: 06:05, 22:00 y 23:30. */
    data class Times(val morning: LocalTime?, val night: LocalTime?, val bed: LocalTime?)

    val DEFAULT = Times(LocalTime.of(6, 5), LocalTime.of(22, 0), LocalTime.of(23, 30))

    /** La rutina de la noche de Val Q (3.14), en corto. Sin datos de la persona. */
    const val NIGHT_ROUTINE = "Diario del día, pendientes al calendario, mochila y ropa lista, y repasa una materia."

    /** Un pago fijo: cuándo vence, su nombre corto y el monto (null en modo discreto). */
    data class Pay(val due: LocalDate, val name: String, val amount: String?)

    private fun time(o: JSONObject, key: String): LocalTime? =
        if (!o.has(key) || o.isNull(key)) null else runCatching { LocalTime.parse(o.getString(key)) }.getOrNull()

    /** Val Q: {"v":1,"app":"valq","kind":"avisos","manana":"06:05","noche":"22:00","cama":"23:30"} (null = apagado). */
    fun parseTimes(message: String): Times? = runCatching {
        val o = JSONObject(message)
        if (o.optInt("v") != 1 || o.optString("app") != "valq" || o.optString("kind") != "avisos") return null
        Times(time(o, "manana"), time(o, "noche"), time(o, "cama"))
    }.getOrNull()

    /** BilleFlash: {"v":1,"app":"billeflash","kind":"pagos","list":[{"d":"2026-11-30","n":"Internet","a":"Bs 249"}]} */
    fun parsePays(message: String): List<Pay>? = runCatching {
        val o = JSONObject(message)
        if (o.optInt("v") != 1 || o.optString("app") != "billeflash" || o.optString("kind") != "pagos") return null
        val arr = o.optJSONArray("list") ?: return emptyList()
        (0 until minOf(arr.length(), 40)).mapNotNull { i ->
            val x = arr.optJSONObject(i) ?: return@mapNotNull null
            val d = runCatching { LocalDate.parse(x.optString("d")) }.getOrNull() ?: return@mapNotNull null
            val n = x.optString("n").trim().take(24).ifEmpty { return@mapNotNull null }
            Pay(d, n, x.optString("a").trim().take(16).takeIf { !x.isNull("a") && it.isNotEmpty() })
        }
    }.getOrNull()

    /** Devuelve true si el mensaje era de avisos (y ya quedó guardado y programado). */
    fun handle(context: Context, appKey: String, message: String): Boolean {
        if (!message.startsWith("{")) return false
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (appKey == "valq") {
            parseTimes(message) ?: return false
            prefs.edit().putString("times", message).apply()
        } else if (appKey == "billeflash") {
            parsePays(message) ?: return false
            prefs.edit().putString("pays", message).apply()
        } else {
            return false
        }
        scheduleAll(context)
        return true
    }

    fun times(context: Context): Times =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("times", null)?.let { parseTimes(it) } ?: DEFAULT

    fun pays(context: Context): List<Pay> =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("pays", null)?.let { parsePays(it) } ?: emptyList()

    /** La próxima vez que toca esa hora (hoy si todavía no pasó; si no, mañana). */
    fun next(now: ZonedDateTime, t: LocalTime): ZonedDateTime {
        val today = now.toLocalDate().atTime(t).atZone(LA_PAZ)
        return if (now.isBefore(today)) today else today.plusDays(1)
    }

    /** El próximo aviso de pago: la noche antes del pago más cercano que todavía no pasó. */
    fun nextPay(now: ZonedDateTime, pays: List<Pay>): ZonedDateTime? =
        pays.map { it.due.minusDays(1).atTime(PAY_TIME).atZone(LA_PAZ) }.filter { now.isBefore(it) }.minOrNull()

    /** Lo que vence mañana (para el aviso). */
    fun dueTomorrow(today: LocalDate, pays: List<Pay>): List<Pay> = pays.filter { it.due == today.plusDays(1) }

    fun scheduleAll(context: Context, now: ZonedDateTime = ZonedDateTime.now(LA_PAZ)) {
        val am = context.getSystemService(AlarmManager::class.java) ?: return
        val t = times(context)
        try {
            plan(context, am, ACTION_MORNING, 40, t.morning?.let { next(now, it) }, alarmClock = true)
            plan(context, am, ACTION_NIGHT, 41, t.night?.let { next(now, it) })
            plan(context, am, ACTION_BED, 42, t.bed?.let { next(now, it) })
            plan(context, am, ACTION_PAY, 43, nextPay(now, pays(context)))
        } catch (_: SecurityException) {
            // Sin permiso de alarmas exactas: no hay avisos (la app sigue igual).
        }
    }

    private fun pending(context: Context, action: String, code: Int): PendingIntent =
        PendingIntent.getBroadcast(context, code, Intent(context, AvisoReceiver::class.java).setAction(action), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun plan(context: Context, am: AlarmManager, action: String, code: Int, at: ZonedDateTime?, alarmClock: Boolean = false) {
        val pi = pending(context, action, code)
        if (at == null) {
            am.cancel(pi)
            return
        }
        val ms = at.toInstant().toEpochMilli()
        val exact = Build.VERSION.SDK_INT < Build.VERSION_CODES.S || am.canScheduleExactAlarms()
        when {
            alarmClock && exact -> am.setAlarmClock(AlarmManager.AlarmClockInfo(ms, WidgetRenderer.open(context, "valq", urge = false)), pi)
            exact -> am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, ms, pi)
            else -> am.setWindow(AlarmManager.RTC_WAKEUP, ms, 5 * 60_000L, pi)
        }
    }

    fun fire(context: Context, action: String, now: ZonedDateTime = ZonedDateTime.now(LA_PAZ)) {
        if (Reminder.allowed(context)) {
            when (action) {
                ACTION_MORNING -> morning(context)
                ACTION_NIGHT -> night(context, now.toLocalDate())
                ACTION_BED -> simple(context, ID_BED, "😴 A la cama", bedText(times(context), now.toLocalTime()), "Es hora 😴")
                ACTION_PAY -> payNotice(context, dueTomorrow(now.toLocalDate(), pays(context)))
            }
        }
        scheduleAll(context, now.plusSeconds(61))
    }

    /** El texto del «Cierre de la noche»: la rutina y, debajo, lo que falta anotar hoy (si falta algo). */
    fun nightText(check: NightCheck.Message?): String = if (check == null) NIGHT_ROUTINE else "$NIGHT_ROUTINE\n${check.text}"

    /** Botones del «Cierre de la noche»: Val Q siempre (ahí está la rutina) y las apps a las que les falta algo. */
    fun nightActions(check: NightCheck.Message?): List<String> = (listOf("valq") + check?.pending.orEmpty()).distinct().take(3)

    private fun night(context: Context, today: LocalDate) {
        // Lo del modo prueba no cuenta: la fecha es simulada.
        val vq = Model.pick(WidgetStore.load(context, "valq")?.takeUnless { it.test }, today)
        val bt = Model.pick(WidgetStore.load(context, "bitacora")?.takeUnless { it.test }, today)
        val bf = WidgetStore.load(context, "billeflash")?.let { Model.pick(it, today) }
        val check = NightCheck.compose(vq, bt, bf)
        simple(context, ID_NIGHT, "🌙 Cierre de la noche", nightText(check), "Es hora 🌙", nightActions(check))
    }

    /** «Mañana te levantas a las 06:05: si te acuestas ahora, duermes 6 h 35 min». */
    fun bedText(t: Times, now: LocalTime): String {
        val wake = t.morning ?: return "Si te acuestas ahora, mañana rindes más."
        var mins = (wake.toSecondOfDay() - now.toSecondOfDay()) / 60
        if (mins <= 0) mins += 24 * 60
        return "Mañana te levantas a las $wake: si te acuestas ahora, duermes ${Texts.minutes(mins)}."
    }

    private fun channel(nm: NotificationManager, id: String, name: String, importance: Int, alarm: Boolean = false) {
        nm.createNotificationChannel(
            NotificationChannel(id, name, importance).apply {
                if (alarm) {
                    val sound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM) ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
                    setSound(sound, AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                    enableVibration(true)
                    vibrationPattern = longArrayOf(0, 700, 300, 700, 300, 700)
                }
                lockscreenVisibility = if (alarm) Notification.VISIBILITY_PUBLIC else Notification.VISIBILITY_PRIVATE
            },
        )
    }

    private fun morning(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java) ?: return
        channel(nm, CH_MORNING, "Buenos días (tu rutina)", NotificationManager.IMPORTANCE_HIGH, alarm = true)
        val icon = Icon.createWithResource(context, R.drawable.ic_stat_flame)
        val stop = PendingIntent.getBroadcast(context, 44, Intent(context, AvisoReceiver::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = Notification.Builder(context, CH_MORNING)
            .setSmallIcon(R.drawable.ic_stat_flame)
            .setColor(0xFFFF7A3D.toInt())
            .setContentTitle("☀️ Buenos días")
            .setContentText("Tu rutina te espera: anota cómo dormiste y empieza.")
            .setCategory(Notification.CATEGORY_ALARM)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setContentIntent(WidgetRenderer.open(context, "valq", urge = false))
            .setAutoCancel(true)
            .setTimeoutAfter(5 * 60_000L)
            .addAction(Notification.Action.Builder(icon, "Empezar", WidgetRenderer.open(context, "valq", urge = false)).build())
            .addAction(Notification.Action.Builder(icon, "Listo", stop).build())
            .build()
        // Se repite hasta que lo toques, como un despertador.
        n.flags = n.flags or Notification.FLAG_INSISTENT
        notify(nm, ID_MORNING, n)
    }

    private fun simple(context: Context, id: Int, title: String, text: String, publicTitle: String, apps: List<String> = emptyList()) {
        val nm = context.getSystemService(NotificationManager::class.java) ?: return
        channel(nm, CH_EVENING, "Cierre de la noche y a la cama", NotificationManager.IMPORTANCE_DEFAULT)
        val icon = Icon.createWithResource(context, R.drawable.ic_stat_flame)
        val public = Notification.Builder(context, CH_EVENING).setSmallIcon(R.drawable.ic_stat_flame).setContentTitle(publicTitle).build()
        val n = Notification.Builder(context, CH_EVENING)
            .setSmallIcon(R.drawable.ic_stat_flame)
            .setColor(0xFFFF7A3D.toInt())
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(Notification.BigTextStyle().bigText(text))
            .setCategory(Notification.CATEGORY_REMINDER)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setPublicVersion(public)
            .setContentIntent(WidgetRenderer.open(context, "valq", urge = false))
            .setAutoCancel(true)
            .apply { for (app in apps) addAction(Notification.Action.Builder(icon, APP_NAMES[app] ?: app, WidgetRenderer.open(context, app, urge = false)).build()) }
            .build()
        notify(nm, id, n)
    }

    private val APP_NAMES = mapOf("valq" to "Val Q", "bitacora" to "Bitácora", "billeflash" to "BilleFlash")

    /** «Internet (Bs 249) · Luz». */
    fun payText(list: List<Pay>): String = list.joinToString(" · ") { p -> if (p.amount != null) "${p.name} (${p.amount})" else p.name }

    private fun payNotice(context: Context, list: List<Pay>) {
        if (list.isEmpty()) return
        val nm = context.getSystemService(NotificationManager::class.java) ?: return
        channel(nm, CH_PAY, "Pagos de mañana", NotificationManager.IMPORTANCE_DEFAULT)
        val public = Notification.Builder(context, CH_PAY).setSmallIcon(R.drawable.ic_stat_flame).setContentTitle("Mañana tienes un pago").build()
        val title = if (list.size == 1) "💸 Mañana tienes un pago" else "💸 Mañana tienes ${list.size} pagos"
        val n = Notification.Builder(context, CH_PAY)
            .setSmallIcon(R.drawable.ic_stat_flame)
            .setColor(0xFFFF7A3D.toInt())
            .setContentTitle(title)
            .setContentText(payText(list))
            .setCategory(Notification.CATEGORY_REMINDER)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setPublicVersion(public)
            .setContentIntent(WidgetRenderer.open(context, "billeflash", urge = false))
            .setAutoCancel(true)
            .build()
        notify(nm, ID_PAY, n)
    }

    private fun notify(nm: NotificationManager, id: Int, n: Notification) {
        try {
            nm.notify(id, n)
        } catch (_: SecurityException) {
            // Sin permiso de avisos.
        }
    }

    fun stopMorning(context: Context) {
        context.getSystemService(NotificationManager::class.java)?.cancel(ID_MORNING)
    }
}

class AvisoReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val action = intent.action ?: return
        if (action == Avisos.ACTION_STOP) Avisos.stopMorning(context) else Avisos.fire(context, action)
    }
}
