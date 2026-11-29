package io.github.jcoronadoccorimanya08.rachas

import android.app.Activity
import android.app.AppOpsManager
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Process
import android.provider.Settings
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId

/**
 * Sueño automático (3.13). Con el permiso «Acceso a datos de uso», Rachas mira SOLO cuándo se prende y se apaga
 * la pantalla (o el celular entero), nunca qué apps usas, y se lo pasa a Val Q, que te lo muestra para confirmar.
 * Nada sale del teléfono.
 *
 * La regla (la tuya):
 * - Si la pantalla queda apagada 2 horas o más en la noche, ahí te dormiste.
 * - Si la apagas y la prendes antes de los 20 minutos, seguías despierto.
 * - Prenderla un ratito (5 min o menos) en la madrugada, antes de las 5:00, no corta tu sueño.
 * - Te levantaste cuando la prendes después de eso.
 * - Siesta: la pantalla apagada entre las 12:00 y las 19:00, de 15 min a 2 h (Val Q te pregunta si fue siesta).
 */
object Sueno {
    /** Un cambio de pantalla: `on` = se prendió (o encendiste el celular). */
    data class Event(val at: Long, val on: Boolean)

    /** Pantalla apagada de `from` a `to` (ms). */
    data class Off(val from: Long, val to: Long) {
        val minutes: Long get() = (to - from) / 60_000
    }

    /** La noche que terminó en `date` (el día en que te levantas). */
    data class Night(val date: LocalDate, val bed: LocalTime, val wake: LocalTime, val wakes: Int)

    data class Nap(val date: LocalDate, val at: LocalTime, val min: Int)

    private const val MIN = 60_000L
    const val SLEEP_MIN = 120L
    const val BRIEF_ON = 5 * MIN
    const val BEFORE_SLEEP_MIN = 30L
    const val AFTER_WAKE_MIN = 20L

    /** Los ratos con la pantalla apagada entre `from` y `to`. Si estaba apagada al empezar (`offAtStart`), cuenta desde `from`. */
    fun offIntervals(events: List<Event>, from: Long, to: Long, offAtStart: Boolean = false): List<Off> {
        val out = ArrayList<Off>()
        var since: Long? = if (offAtStart) from else null
        for (e in events.sortedBy { it.at }) {
            if (e.at < from || e.at > to) continue
            if (!e.on && since == null) since = e.at
            else if (e.on && since != null) {
                if (e.at > since) out.add(Off(since, e.at))
                since = null
            }
        }
        if (since != null && to > since) out.add(Off(since, to))
        return out
    }

    private fun at(date: LocalDate, h: Int, zone: ZoneId): Long = date.atTime(h, 0).atZone(zone).toInstant().toEpochMilli()
    private fun clock(ms: Long, zone: ZoneId): LocalTime = Instant.ofEpochMilli(ms).atZone(zone).toLocalTime().withSecond(0).withNano(0)

    /** La noche que termina en `date`: de las 18:00 del día anterior a las 14:00. Null si no hubo 2 h seguidas apagada. */
    fun night(offs: List<Off>, date: LocalDate, zone: ZoneId = LA_PAZ): Night? {
        val winFrom = at(date.minusDays(1), 18, zone)
        val winTo = at(date, 14, zone)
        val list = offs.mapNotNull { o ->
            val f = maxOf(o.from, winFrom)
            val t = minOf(o.to, winTo)
            if (t > f) Off(f, t) else null
        }.sortedBy { it.from }
        val main = list.filter { it.minutes >= SLEEP_MIN }.maxByOrNull { it.minutes } ?: return null
        var i = list.indexOf(main)
        var start = main.from
        var end = main.to
        var wakes = 0
        // Antes: si ya estabas dormido (media hora o más) y prendiste un ratito, el sueño empezó antes.
        var j = i - 1
        while (j >= 0) {
            val p = list[j]
            if (start - p.to <= BRIEF_ON && p.minutes >= BEFORE_SLEEP_MIN) {
                start = p.from
                wakes++
                j--
            } else break
        }
        // Después: prenderla un ratito antes de las 5:00 y volver a dormir no corta.
        val five = date.atTime(5, 0).atZone(zone).toInstant().toEpochMilli()
        i++
        while (i < list.size) {
            val n = list[i]
            if (n.from - end <= BRIEF_ON && end < five && n.minutes >= AFTER_WAKE_MIN) {
                end = n.to
                wakes++
                i++
            } else break
        }
        return Night(date, clock(start, zone), clock(end, zone), wakes)
    }

    /** Posibles siestas de ese día (12:00 a 19:00, de 15 min a 2 h). */
    fun naps(offs: List<Off>, date: LocalDate, zone: ZoneId = LA_PAZ): List<Nap> {
        val from = at(date, 12, zone)
        val to = at(date, 19, zone)
        return offs.filter { it.from >= from && it.from < to && it.minutes in 15..120 }.map { Nap(date, clock(it.from, zone), it.minutes.toInt()) }
    }

    // ---------------------------------------------------------------- En el teléfono

    fun supported(): Boolean = Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q

    fun hasAccess(context: Context): Boolean {
        if (!supported()) return false
        val ops = context.getSystemService(AppOpsManager::class.java) ?: return false
        val mode = ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), context.packageName)
        return mode == AppOpsManager.MODE_ALLOWED
    }

    /** Solo los eventos de pantalla y de encender o apagar el celular. Los de las apps ni se miran. */
    private fun events(context: Context, from: Long, to: Long): Pair<List<Event>, Boolean> {
        val usm = context.getSystemService(UsageStatsManager::class.java) ?: return emptyList<Event>() to false
        val out = ArrayList<Event>()
        var lastBefore: Boolean? = null
        val it = usm.queryEvents(from - 6 * 60 * MIN, to)
        val e = UsageEvents.Event()
        while (it.hasNextEvent()) {
            it.getNextEvent(e)
            val on = when (e.eventType) {
                UsageEvents.Event.SCREEN_INTERACTIVE, UsageEvents.Event.DEVICE_STARTUP -> true
                UsageEvents.Event.SCREEN_NON_INTERACTIVE, UsageEvents.Event.DEVICE_SHUTDOWN -> false
                else -> continue
            }
            if (e.timeStamp < from) lastBefore = on else out.add(Event(e.timeStamp, on))
        }
        return out to (lastBefore == false)
    }

    /** Lo que se le manda a Val Q: las 3 últimas noches y las siestas de hoy y ayer. Solo horas. */
    fun message(context: Context, today: LocalDate = LocalDate.now(LA_PAZ)): String {
        val o = JSONObject().put("v", 1).put("app", "rachas").put("kind", "sueno")
        if (!hasAccess(context)) return o.put("acceso", false).toString()
        val from = at(today.minusDays(3), 18, LA_PAZ)
        val to = System.currentTimeMillis()
        val (evs, offAtStart) = events(context, from, to)
        return build(offIntervals(evs, from, to, offAtStart), today, o).toString()
    }

    fun build(offs: List<Off>, today: LocalDate, o: JSONObject = JSONObject().put("v", 1).put("app", "rachas").put("kind", "sueno")): JSONObject {
        val nights = JSONArray()
        for (d in listOf(today.minusDays(2), today.minusDays(1), today)) {
            night(offs, d)?.let { n -> nights.put(JSONObject().put("d", n.date.toString()).put("bed", n.bed.toString()).put("wake", n.wake.toString()).put("wakes", n.wakes)) }
        }
        val naps = JSONArray()
        for (d in listOf(today.minusDays(1), today)) for (n in naps(offs, d)) naps.put(JSONObject().put("d", n.date.toString()).put("at", n.at.toString()).put("min", n.min))
        return o.put("acceso", true).put("noches", nights).put("siestas", naps)
    }
}

/**
 * La página de Val Q abre esto con «intent://sueno#Intent;scheme=rachas;…» (un toque en «Activar»). Lleva a
 * «Acceso a datos de uso» en Ajustes del teléfono y se cierra. No hace nada más.
 */
class SuenoLinkActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val withApp = Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS).setData(Uri.fromParts("package", packageName, null))
        try {
            startActivity(withApp)
        } catch (_: Exception) {
            try {
                startActivity(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))
            } catch (_: Exception) {
                // Sin pantalla de ajustes: no hay nada que hacer.
            }
        }
        finish()
    }
}
