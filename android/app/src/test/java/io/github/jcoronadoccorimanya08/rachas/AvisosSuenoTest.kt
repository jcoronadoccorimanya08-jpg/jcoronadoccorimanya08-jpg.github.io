package io.github.jcoronadoccorimanya08.rachas

import android.app.AlarmManager
import android.app.NotificationManager
import android.content.Context
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/** Avisos de la mañana, la noche y los pagos; sueño automático (con datos de ejemplo); «Todo en uno». */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class AvisosSuenoTest {
    private val ctx: Context get() = RuntimeEnvironment.getApplication()
    private fun at(text: String) = LocalDateTime.parse(text).atZone(LA_PAZ)
    private fun ms(text: String) = at(text).toInstant().toEpochMilli()

    // ------------------------------------------------------------ Avisos

    @Test
    fun entiendeLasHorasDeValQyLosPagosDeBilleFlash() {
        val t = Avisos.parseTimes("""{"v":1,"app":"valq","kind":"avisos","manana":"06:05","noche":null,"cama":"23:30"}""")!!
        assertEquals(LocalTime.of(6, 5), t.morning)
        assertNull(t.night)
        assertEquals(LocalTime.of(23, 30), t.bed)
        assertNull(Avisos.parseTimes("""{"v":1,"app":"valq","today":"2026-11-29"}"""))
        val p = Avisos.parsePays("""{"v":1,"app":"billeflash","kind":"pagos","list":[{"d":"2026-11-30","n":"Internet","a":"Bs 249"},{"d":"2026-12-05","n":"Depa","a":null},{"d":"mal","n":"x"}]}""")!!
        assertEquals(2, p.size)
        assertEquals("Bs 249", p[0].amount)
        assertNull(p[1].amount)
        assertEquals("Internet (Bs 249) · Depa", Avisos.payText(p))
    }

    @Test
    fun calculaLaProximaVezYLaNocheAntesDelPago() {
        val now = at("2026-11-29T05:00:00")
        assertEquals(at("2026-11-29T06:05:00"), Avisos.next(now, LocalTime.of(6, 5)))
        assertEquals(at("2026-11-30T06:05:00"), Avisos.next(at("2026-11-29T06:10:00"), LocalTime.of(6, 5)))
        val pays = listOf(Avisos.Pay(LocalDate.parse("2026-11-30"), "Internet", null), Avisos.Pay(LocalDate.parse("2026-12-05"), "Depa", null))
        assertEquals(at("2026-11-29T20:00:00"), Avisos.nextPay(now, pays))
        assertEquals(at("2026-12-04T20:00:00"), Avisos.nextPay(at("2026-11-29T20:01:00"), pays))
        assertEquals(listOf("Internet"), Avisos.dueTomorrow(LocalDate.parse("2026-11-29"), pays).map { it.name })
        assertEquals("Mañana te levantas a las 06:05: si te acuestas ahora, duermes 6 h 35 min.", Avisos.bedText(Avisos.DEFAULT, LocalTime.of(23, 30)))
    }

    @Test
    fun programaLaAlarmaDeLaMananaYSuenaInsistente() {
        shadowOf(RuntimeEnvironment.getApplication()).grantPermissions(android.Manifest.permission.POST_NOTIFICATIONS)
        assertTrue(Avisos.handle(ctx, "valq", """{"v":1,"app":"valq","kind":"avisos","manana":"06:05","noche":"23:00","cama":"23:30"}"""))
        val am = ctx.getSystemService(AlarmManager::class.java)
        // Con permiso de alarmas exactas va como despertador; sin él, igual queda programada.
        assertTrue(am.nextAlarmClock != null || shadowOf(am).scheduledAlarms.isNotEmpty())
        Avisos.fire(ctx, Avisos.ACTION_MORNING)
        val nm = shadowOf(ctx.getSystemService(NotificationManager::class.java))
        val n = nm.allNotifications.firstOrNull { it.extras.getString("android.title") == "☀️ Buenos días" }
        assertNotNull(n)
        assertTrue(n!!.flags and android.app.Notification.FLAG_INSISTENT != 0)
        // La de los pagos: en la pantalla de bloqueo solo dice algo general.
        assertTrue(Avisos.handle(ctx, "billeflash", """{"v":1,"app":"billeflash","kind":"pagos","list":[{"d":"${LocalDate.now(LA_PAZ).plusDays(1)}","n":"Internet","a":"Bs 249"}]}"""))
        Avisos.fire(ctx, Avisos.ACTION_PAY)
        val pay = nm.allNotifications.firstOrNull { it.extras.getString("android.title")?.contains("pago") == true }
        assertNotNull(pay)
        assertEquals("Mañana tienes un pago", pay!!.publicVersion.extras.getString("android.title"))
        assertFalse(Avisos.handle(ctx, "bitacora", """{"v":1,"app":"bitacora","kind":"avisos"}"""))
    }

    /** 3.14: a las 22:00 «Cierre de la noche» (sin el recordatorio de las 22:30) y a las 23:30 «A la cama». */
    @Test
    fun cierreDeLaNocheALas22YCamaALas2330() {
        assertEquals(LocalTime.of(22, 0), Avisos.DEFAULT.night)
        assertEquals(LocalTime.of(23, 30), Avisos.DEFAULT.bed)
        shadowOf(RuntimeEnvironment.getApplication()).grantPermissions(android.Manifest.permission.POST_NOTIFICATIONS)
        // Sin datos de las apps: la rutina y lo que falta anotar, con el botón de Val Q.
        Avisos.fire(ctx, Avisos.ACTION_NIGHT, at("2026-11-29T22:00:00"))
        val nm = shadowOf(ctx.getSystemService(NotificationManager::class.java))
        val n = nm.allNotifications.firstOrNull { it.extras.getString("android.title") == "🌙 Cierre de la noche" }
        assertNotNull(n)
        val text = n!!.extras.getCharSequence("android.bigText").toString()
        assertTrue(text, text.startsWith(Avisos.NIGHT_ROUTINE))
        assertTrue(text, text.contains("Val Q") && text.contains("Bitácora"))
        assertFalse(text, text.contains("Diario:"))
        assertEquals(listOf("Val Q", "Bitácora"), n.actions.map { it.title.toString() })
        // En la pantalla de bloqueo solo dice «Es hora».
        assertEquals("Es hora 🌙", n.publicVersion.extras.getString("android.title"))
        assertEquals(android.app.Notification.VISIBILITY_PRIVATE, n.visibility)
        // A la cama: con la hora de levantarte.
        Avisos.fire(ctx, Avisos.ACTION_BED, at("2026-11-29T23:30:00"))
        val bed = nm.allNotifications.firstOrNull { it.extras.getString("android.title") == "😴 A la cama" }
        assertNotNull(bed)
        assertEquals("Es hora 😴", bed!!.publicVersion.extras.getString("android.title"))
        // El canal viejo del recordatorio de las 22:30 se borra al actualizar.
        ctx.getSystemService(NotificationManager::class.java).createNotificationChannel(
            android.app.NotificationChannel("recordatorio", "Recordatorio", NotificationManager.IMPORTANCE_DEFAULT),
        )
        Ticker.scheduleAll(ctx)
        assertNull(ctx.getSystemService(NotificationManager::class.java).getNotificationChannel("recordatorio"))
    }

    // ------------------------------------------------------------ Sueño (datos de ejemplo)

    private fun ev(t: String, on: Boolean) = Sueno.Event(ms(t), on)

    @Test
    fun laNocheConTuRegla() {
        val events = listOf(
            ev("2026-11-28T23:00:00", false), ev("2026-11-28T23:15:00", true), // apagaste 15 min: seguías despierto
            ev("2026-11-29T00:40:00", false), ev("2026-11-29T03:10:00", true), // dormido
            ev("2026-11-29T03:12:00", false), ev("2026-11-29T06:02:00", true), // viste la hora: no corta
            ev("2026-11-29T06:05:00", false), ev("2026-11-29T06:40:00", true), // la rutina: ya te levantaste
            ev("2026-11-29T14:10:00", false), ev("2026-11-29T14:35:00", true), // siesta
        )
        val offs = Sueno.offIntervals(events, ms("2026-11-28T12:00:00"), ms("2026-11-29T20:00:00"))
        val n = Sueno.night(offs, LocalDate.parse("2026-11-29"))!!
        assertEquals(LocalTime.of(0, 40), n.bed)
        assertEquals(LocalTime.of(6, 2), n.wake)
        assertEquals(1, n.wakes)
        assertEquals(listOf(Sueno.Nap(LocalDate.parse("2026-11-29"), LocalTime.of(14, 10), 25)), Sueno.naps(offs, LocalDate.parse("2026-11-29")))
        // Sin 2 horas seguidas apagada, no hay noche.
        assertNull(Sueno.night(Sueno.offIntervals(listOf(ev("2026-11-29T01:00:00", false), ev("2026-11-29T02:30:00", true)), ms("2026-11-28T12:00:00"), ms("2026-11-29T12:00:00")), LocalDate.parse("2026-11-29")))
        // Lo que va a Val Q: solo horas.
        val o = Sueno.build(offs, LocalDate.parse("2026-11-29"))
        assertTrue(o.getBoolean("acceso"))
        val night = o.getJSONArray("noches").getJSONObject(0)
        assertEquals("00:40", night.getString("bed"))
        assertEquals("06:02", night.getString("wake"))
        assertEquals("14:10", o.getJSONArray("siestas").getJSONObject(0).getString("at"))
    }

    @Test
    fun siYaEstabaApagadaAlEmpezarTambienCuenta() {
        val offs = Sueno.offIntervals(listOf(ev("2026-11-29T05:58:00", true)), ms("2026-11-28T18:00:00"), ms("2026-11-29T12:00:00"), offAtStart = true)
        assertEquals(1, offs.size)
        val n = Sueno.night(offs, LocalDate.parse("2026-11-29"))!!
        assertEquals(LocalTime.of(18, 0), n.bed)
        assertEquals(LocalTime.of(5, 58), n.wake)
    }

    @Test
    fun sinEventosNoInventaNada() {
        // En el simulador el permiso viene dado y no hay eventos de pantalla: no hay noches ni siestas.
        val o = JSONObject(Sueno.message(ctx))
        assertEquals("sueno", o.getString("kind"))
        if (o.getBoolean("acceso")) {
            assertEquals(0, o.getJSONArray("noches").length())
            assertEquals(0, o.getJSONArray("siestas").length())
        }
    }

    // ------------------------------------------------------------ Todo en uno

    @Test
    fun todoEnUnoSinDatosPideAbrirCadaApp() {
        val rows = Todo.rows(ctx, LocalDate.parse("2026-11-29"))
        // 3.14: sin Mi Diario.
        assertEquals(listOf("valq", "bitacora", "billeflash", "focusflow"), rows.map { it.app })
        assertTrue(rows.all { it.value == "Ábrela desde Rachas" })
        assertNotNull(Todo.render(ctx, at("2026-11-29T10:00:00")))
    }

    @Test
    fun todoEnUnoConValQyFocusFlow() {
        val today = "2026-11-29"
        val vq = """{"v":1,"app":"valq","accent":"verde","today":"$today","dayNumber":22,"cycleLength":90,"start":"2026-11-08","streak":4,"todayPct":72,"todayWon":true,"goal":65,"need":0,"left":2,"days":[],"core":[],"phrase":"","badges":0,"ahead":[]}"""
        assertTrue(WidgetStore.save(ctx, "valq", vq))
        val ff = """{"v":1,"app":"focusflow","accent":"verde","today":"$today","dayNumber":5,"streak":2,"todayPct":40,"days":[],"focusMin":75,"focusGoal":150,"treeStage":3,"treeLabel":"Se llena de hojas","treeNext":null,"reviewsDue":0,"examIn":null,"examName":null,"ahead":[]}"""
        WidgetStore.save(ctx, "focusflow", ff)
        val rows = Todo.rows(ctx, LocalDate.parse(today)).associateBy { it.app }
        assertEquals("72 % · ganado ✓ · 🔥 4", rows.getValue("valq").value)
        assertTrue(rows.getValue("valq").done)
        assertTrue(rows.getValue("focusflow").value.startsWith("1 h 15 min"))
    }
}
