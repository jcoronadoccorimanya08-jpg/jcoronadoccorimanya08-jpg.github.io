package io.github.jcoronadoccorimanya08.rachas

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Shader
import android.view.View
import android.widget.FrameLayout
import org.json.JSONArray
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
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZonedDateTime
import kotlin.math.roundToInt

/**
 * Dibuja los widgets con datos DE EJEMPLO (nada personal) y guarda las imágenes para revisarlas sin teléfono.
 * También genera la vista previa de la lista de widgets (res/drawable-nodpi/preview_*.png) si se pide
 * con RACHAS_PREVIEW_RES=1. Las imágenes van a RACHAS_PREVIEWS (o a build/previews).
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class WidgetPreviewTest {
    private val ctx: Context get() = RuntimeEnvironment.getApplication()
    private val out: File by lazy { File(System.getenv("RACHAS_PREVIEWS") ?: "build/previews").apply { mkdirs() } }

    // ------------------------------------------------------------ Datos de ejemplo

    private val start = LocalDate.parse("2026-11-09")

    private fun at(text: String): ZonedDateTime = LocalDateTime.parse(text).atZone(LA_PAZ)

    private fun days(today: LocalDate, pcts: List<Int>, goal: Int = 65): JSONArray {
        val arr = JSONArray()
        val first = today.minusDays((pcts.size - 1).toLong())
        pcts.forEachIndexed { i, p -> arr.put(JSONObject().put("d", first.plusDays(i.toLong()).toString()).put("p", p).put("w", p >= goal)) }
        return arr
    }

    private fun valqFrame(
        today: LocalDate,
        streak: Int,
        pcts: List<Int>,
        coreDone: List<Boolean>,
        need: Int?,
        left: Int,
        phrase: String,
        badges: Int = 0,
        notToday: Set<Int> = emptySet(),
    ): JSONObject {
        val dayNumber = (today.toEpochDay() - start.toEpochDay() + 1).toInt()
        val weekStart = start.plusDays(((dayNumber - 1) / 7 * 7).toLong())
        val todayPct = if (dayNumber >= 1) pcts.last() else 0
        val week = JSONObject().put("n", (dayNumber - 1) / 7 + 1).put("start", weekStart.toString()).put("len", 7)
            .put("won", if (dayNumber >= 1) pcts.takeLast((today.toEpochDay() - weekStart.toEpochDay() + 1).toInt()).count { it >= 65 } else 0).put("goal", 6)
        val names = listOf("Dormir", "Rutina", "Gym", "Bloque", "Lectura", "Anki", "Meditar", "Diario", "Noche", "Paseo", "Orden").take(coreDone.size)
        val core = JSONArray()
        names.forEachIndexed { i, n -> core.put(JSONObject().put("n", n).put("done", coreDone[i]).put("counts", i !in notToday)) }
        return JSONObject()
            .put("today", today.toString())
            .put("dayNumber", maxOf(0, dayNumber))
            .put("cycleLength", 90)
            .put("start", start.toString())
            .put("streak", streak)
            .put("todayPct", todayPct)
            .put("todayWon", dayNumber >= 1 && todayPct >= 65)
            .put("goal", 65)
            .put("need", need ?: JSONObject.NULL)
            .put("left", left)
            .put("days", if (dayNumber >= 1) days(today, pcts) else JSONArray())
            .put("week", week)
            .put("prize", JSONObject().put("name", "Gran premio").put("daysLeft", (start.plusDays(89).toEpochDay() - today.toEpochDay()).toInt()))
            .put("core", core)
            .put("phrase", phrase)
            .put("badges", badges)
    }

    private fun payload(app: String, frame: JSONObject, ahead: List<JSONObject> = emptyList(), test: Boolean = false, accent: String = "verde"): String {
        val o = JSONObject(frame.toString()).put("v", 1).put("app", app).put("accent", accent).put("ahead", JSONArray(ahead))
        if (test) o.put("test", true)
        return o.toString()
    }

    /** Cinco hábitos de ejemplo: días seguidos, % limpio y cómo van hoy (0 sin marcar, 1 ok, 2 caída). */
    private val sampleHabits = listOf(Triple(9, 100, 1), Triple(9, 100, 1), Triple(2, 79, 1), Triple(9, 93, 0), Triple(5, 86, 1))

    private fun bitacoraFrame(today: LocalDate, streak: Int, pcts: List<Int>, done: Boolean, next: Int?, badges: Int = 0, habits: List<Triple<Int, Int, Int>> = sampleHabits): JSONObject {
        val dayNumber = (today.toEpochDay() - start.toEpochDay() + 1).toInt()
        val weekStart = start.plusDays(((dayNumber - 1) / 7 * 7).toLong())
        val todayPct = if (dayNumber >= 1) pcts.last() else 0
        val week = JSONObject().put("n", (dayNumber - 1) / 7 + 1).put("start", weekStart.toString()).put("len", 7)
            .put("won", if (dayNumber >= 1) pcts.takeLast((today.toEpochDay() - weekStart.toEpochDay() + 1).toInt()).count { it == 100 } else 0)
        return JSONObject()
            .put("today", today.toString())
            .put("dayNumber", maxOf(0, dayNumber))
            .put("cycleLength", 90)
            .put("start", start.toString())
            .put("streak", streak)
            .put("best", streak)
            .put("todayPct", todayPct)
            .put("todayWon", dayNumber >= 1 && todayPct == 100)
            .put("todayDone", done)
            .put("days", if (dayNumber >= 1) days(today, pcts, 100) else JSONArray())
            .put("week", week)
            .put("savedBs", if (dayNumber >= 1) 1234 else 0)
            .put("horas", if (dayNumber >= 1) 12.5 else 0.0)
            .put("nextStep", next ?: JSONObject.NULL)
            .put("nextKind", JSONObject.NULL)
            .put("step", 7)
            .put("badges", badges)
            .put("habits", JSONArray(if (dayNumber >= 1) habits.map { (st, pc, t) -> JSONObject().put("s", st).put("p", pc).put("t", t) } else emptyList()))
    }

    private val thu = LocalDate.parse("2026-11-26")
    private val valqPcts = listOf(70, 80, 66, 90, 75, 68, 88, 71, 95, 82, 85, 70, 92, 72)

    private fun valqScenarios(): List<Triple<String, String?, ZonedDateTime>> = listOf(
        Triple(
            "valq-1-dia-ganado",
            payload("valq", valqFrame(thu, 12, valqPcts, listOf(true, true, true, false), 0, 3, "¡Gran racha! Día ganado", badges = 1)),
            at("2026-11-26T18:40:00"),
        ),
        Triple(
            "valq-2-noche-falta",
            payload("valq", valqFrame(thu, 11, valqPcts.dropLast(1) + 45, listOf(true, true, false, false), 2, 6, "¡Gran racha! Hoy también", badges = 1)),
            at("2026-11-26T21:40:00"),
        ),
        Triple(
            "valq-3-semana-ganada",
            payload("valq", valqFrame(LocalDate.parse("2026-11-28"), 14, valqPcts.drop(2) + listOf(78, 81), listOf(true, true, true, true), 0, 0, "¡Gran racha! Día ganado", badges = 1), accent = "violeta"),
            at("2026-11-28T20:10:00"),
        ),
        Triple(
            "valq-8-nucleo-de-5",
            payload("valq", valqFrame(thu, 12, valqPcts, listOf(true, true, true, false, true), 0, 2, "¡Gran racha! Día ganado", badges = 1)),
            at("2026-11-26T18:40:00"),
        ),
        // 3.14: núcleo de 9 (no entra con nombres: va «hechos/total» y lo que falta).
        Triple(
            "valq-9-nucleo-de-9",
            payload("valq", valqFrame(thu, 12, valqPcts.dropLast(1) + 55, listOf(true, true, true, false, true, false, true, false, false), 2, 4, "¡Gran racha! Hoy también", badges = 1)),
            at("2026-11-26T18:40:00"),
        ),
        Triple(
            "valq-10-nucleo-completo",
            payload("valq", valqFrame(thu, 12, valqPcts, List(9) { true }, 0, 0, "¡Gran racha! Día ganado", badges = 1)),
            at("2026-11-26T20:10:00"),
        ),
        // Sábado: 9 + 2 del fin de semana; uno no cuenta hoy (no entra en el total).
        Triple(
            "valq-11-finde-11",
            payload("valq", valqFrame(LocalDate.parse("2026-11-28"), 14, valqPcts.drop(2) + listOf(78, 40), listOf(true, true, false, false, false, false, false, false, false, false, false), 4, 8, "¡Gran racha! Hoy también", notToday = setOf(10))),
            at("2026-11-28T10:10:00"),
        ),
        Triple(
            "valq-12-antes-del-ciclo-9",
            payload("valq", valqFrame(LocalDate.parse("2026-11-08"), 0, emptyList(), List(9) { false }, null, 0, "Tu ciclo está por empezar")),
            at("2026-11-08T14:00:00"),
        ),
        Triple("valq-4-sin-datos", null, at("2026-11-08T14:00:00")),
        Triple(
            "valq-5-antes-del-ciclo",
            payload("valq", valqFrame(LocalDate.parse("2026-11-08"), 0, emptyList(), listOf(false, false, false, false), null, 0, "Tu ciclo está por empezar")),
            at("2026-11-08T14:00:00"),
        ),
        Triple(
            "valq-6-modo-prueba",
            payload("valq", valqFrame(LocalDate.parse("2026-11-13"), 4, listOf(80, 72, 90, 66, 30), listOf(true, false, false, false), 2, 7, "Vas encendido, sigue"), test = true),
            at("2026-11-08T14:00:00"),
        ),
        Triple(
            "valq-7-empieza-hoy",
            payload("valq", valqFrame(LocalDate.parse("2026-11-08"), 0, emptyList(), listOf(false, false, false, false), null, 0, "Tu ciclo está por empezar"), ahead = listOf(valqFrame(start, 0, listOf(0), listOf(false, false, false, false), 4, 9, "Hoy empieza tu racha"))),
            at("2026-11-09T07:30:00"),
        ),
    )

    private fun bitacoraScenarios(): List<Triple<String, String?, ZonedDateTime>> = listOf(
        Triple("bitacora-1-dia-limpio", payload("bitacora", bitacoraFrame(thu, 9, listOf(100, 100, 50, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100), true, 5)), at("2026-11-26T18:40:00")),
        Triple("bitacora-2-noche-falta", payload("bitacora", bitacoraFrame(thu, 8, listOf(100, 100, 50, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 50), false, 6, habits = listOf(Triple(8, 100, 1), Triple(0, 86, 2), Triple(3, 79, 0), Triple(8, 93, 0), Triple(5, 86, 1)))), at("2026-11-26T21:40:00")),
        Triple("bitacora-3-sin-datos", null, at("2026-11-08T14:00:00")),
        Triple("bitacora-4-antes-del-ciclo", payload("bitacora", bitacoraFrame(LocalDate.parse("2026-11-08"), 0, emptyList(), false, 7)), at("2026-11-08T14:00:00")),
        Triple("bitacora-5-insignia", payload("bitacora", bitacoraFrame(LocalDate.parse("2026-11-24"), 15, List(14) { if (it == 4) 50 else 100 }, true, 6, badges = 2), accent = "lima"), at("2026-11-24T12:00:00")),
        Triple("bitacora-6-siete-habitos", payload("bitacora", bitacoraFrame(thu, 9, List(14) { 100 }, false, 5, habits = sampleHabits + listOf(Triple(9, 100, 1), Triple(0, 0, 0)))), at("2026-11-26T18:40:00")),
        Triple("bitacora-7-diez-habitos", payload("bitacora", bitacoraFrame(thu, 9, List(14) { 100 }, false, 5, habits = tenHabits)), at("2026-11-26T18:40:00")),
        Triple("bitacora-8-meta-del-ciclo", payload("bitacora", bitacoraFrame(thu, 90, List(14) { 100 }, true, null, habits = tenHabits.map { Triple(90, 100, 1) })), at("2026-11-26T18:40:00")),
    )

    /** Diez hábitos de ejemplo (el máximo de Bitácora 2.12): el último recién agregado, sin días todavía. */
    private val tenHabits = sampleHabits + listOf(Triple(9, 100, 1), Triple(7, 88, 1), Triple(9, 100, 0), Triple(3, 75, 2), Triple(0, 0, 0))

    /** BilleFlash, con montos inventados. */
    private fun billeFrame(today: LocalDate, streak: Int, pcts: List<Int>, spent: Double?, limit: Double?, available: Double?, usePct: Int, closed: Int?, urgent: String?, nextIn: Int? = 9): JSONObject =
        JSONObject().put("today", today.toString()).put("dayNumber", 12).put("streak", streak)
            .put("closedPct", closed ?: JSONObject.NULL)
            .put("days", days(today, pcts, 1))
            .put("spent", spent ?: JSONObject.NULL).put("limit", limit ?: JSONObject.NULL).put("available", available ?: JSONObject.NULL)
            .put("nextIn", nextIn ?: JSONObject.NULL).put("usePct", usePct).put("urgent", urgent ?: JSONObject.NULL)
            .put("antojos", if (spent != null && limit != null && spent <= limit) 4.5 else JSONObject.NULL)
            .put("goal", JSONObject().put("pct", 30).put("name", if (spent == null) JSONObject.NULL else "Fondo").put("saved", if (spent == null) JSONObject.NULL else 150.0).put("target", if (spent == null) JSONObject.NULL else 500.0))

    private fun billePayload(frame: JSONObject, discreet: Boolean = false): String =
        JSONObject(payload("billeflash", frame)).put("discreet", discreet).toString()

    private fun billeScenarios(): List<Triple<String, String?, ZonedDateTime>> = listOf(
        Triple("billeflash-1-dentro", billePayload(billeFrame(thu, 6, listOf(100, 100, 75, 100, 100, 85, 0), 28.0, 46.7, 520.5, 60, null, "Cobrar a Ana hoy")), at("2026-11-26T18:40:00")),
        Triple("billeflash-2-pasado-noche", billePayload(billeFrame(thu, 6, listOf(100, 100, 75, 100, 100, 85, 0), 61.0, 46.7, 480.0, 131, null, null)), at("2026-11-26T22:10:00")),
        Triple("billeflash-3-cerrado", billePayload(billeFrame(thu, 7, listOf(100, 100, 75, 100, 100, 85, 100), 30.0, 46.7, 510.0, 64, 100, null)), at("2026-11-26T23:00:00")),
        Triple("billeflash-4-discreto", billePayload(billeFrame(thu, 6, listOf(100, 100, 75, 100, 100, 85, 0), null, null, null, 60, null, "Internet atrasado"), discreet = true), at("2026-11-26T18:40:00")),
        Triple("billeflash-5-sin-datos", null, at("2026-11-26T18:40:00")),
        Triple("billeflash-6-soles-vino", JSONObject(billePayload(billeFrame(thu, 3, listOf(100, 100, 100, 75, 0), 1.5, 3.0, 2.8, 50, null, null))).put("cur", "PEN").put("accent", "vino").toString(), at("2026-11-26T17:00:00")),
    )

    /** Focus Flow, con datos inventados. */
    private fun focusPayload(minutes: Int, stage: Int, label: String, next: String?, reviews: Int, exam: Int?): String {
        val goal = 150
        val f = JSONObject().put("today", thu.toString()).put("dayNumber", 12).put("streak", 4).put("todayPct", minOf(100, minutes * 100 / goal))
            .put("days", days(thu, listOf(100, 60, 100, 30, 100, 0, minOf(100, minutes * 100 / goal)), 1))
            .put("focusMin", minutes).put("focusGoal", goal).put("treeStage", stage).put("treeLabel", label).put("treeNext", next ?: JSONObject.NULL)
            .put("reviewsDue", reviews).put("examIn", exam ?: JSONObject.NULL).put("examName", if (exam != null) "Parcial" else JSONObject.NULL)
        return payload("focusflow", f)
    }

    // ------------------------------------------------------------ Dibujo

    private fun store(app: String, json: String?) {
        val e = ctx.getSharedPreferences("widgets", Context.MODE_PRIVATE).edit()
        if (json == null) e.remove(app) else e.putString(app, json)
        e.commit()
    }

    private fun widgetBitmap(app: String, now: ZonedDateTime, wDp: Int = 333, hDp: Int = 180): Bitmap {
        val rv = WidgetRenderer.render(ctx, app, wDp, hDp, now)
        val view = rv.apply(ctx, FrameLayout(ctx))
        val d = ctx.resources.displayMetrics.density
        val w = (wDp * d).roundToInt()
        val h = (hDp * d).roundToInt()
        view.measure(View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY))
        view.layout(0, 0, w, h)
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        view.draw(Canvas(bmp))
        return bmp
    }

    /** El widget sobre un fondo oscuro parecido a una pantalla de inicio. */
    private fun onWallpaper(widgets: List<Bitmap>): Bitmap {
        val d = ctx.resources.displayMetrics.density
        val pad = (24 * d).roundToInt()
        val gap = (22 * d).roundToInt()
        val w = widgets.maxOf { it.width } + 2 * pad
        val h = widgets.sumOf { it.height } + gap * (widgets.size - 1) + 2 * pad
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(bmp)
        c.drawPaint(Paint().apply { shader = LinearGradient(0f, 0f, 0f, h.toFloat(), 0xFF2B3550.toInt(), 0xFF3A2E3C.toInt(), Shader.TileMode.CLAMP) })
        var y = pad.toFloat()
        widgets.forEach {
            c.drawBitmap(it, pad.toFloat(), y, null)
            y += it.height + gap
        }
        return bmp
    }

    private fun save(bmp: Bitmap, file: File) {
        file.parentFile?.mkdirs()
        file.outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    @Test
    fun dibujaLosWidgets() {
        val all = ArrayList<Pair<String, Bitmap>>()
        for ((name, json, now) in valqScenarios()) {
            store("valq", json)
            all.add(name to widgetBitmap("valq", now))
        }
        for ((name, json, now) in bitacoraScenarios()) {
            store("bitacora", json)
            all.add(name to widgetBitmap("bitacora", now))
        }
        for ((name, json, now) in billeScenarios()) {
            store("billeflash", json)
            all.add(name to widgetBitmap("billeflash", now))
        }
        for ((name, json, now) in listOf(
            Triple("focus-1-semilla", focusPayload(0, 0, "Semilla", "25 min: brota el tronco", 0, null), at("2026-11-26T09:00:00")),
            Triple("focus-2-hojas", focusPayload(75, 3, "Se llena de hojas", "45 min: florece", 2, 12), at("2026-11-26T16:00:00")),
            Triple("focus-3-frutos", focusPayload(190, 5, "Da frutos", null, 0, 1), at("2026-11-26T21:00:00")),
        )) {
            store("focusflow", json)
            all.add(name to widgetBitmap("focusflow", now))
        }
        all.forEach { (name, bmp) -> save(onWallpaper(listOf(bmp)), File(out, "$name.png")) }
        // La pantalla de inicio: Bitácora arriba y Val Q abajo, como en tu teléfono.
        save(onWallpaper(listOf(all.first { it.first == "bitacora-1-dia-limpio" }.second, all.first { it.first == "valq-1-dia-ganado" }.second)), File(out, "pantalla.png"))

        if (System.getenv("RACHAS_PREVIEW_RES") == "1") {
            val res = File(System.getenv("RACHAS_RES_DIR") ?: "src/main/res/drawable-nodpi")
            save(all.first { it.first == "valq-1-dia-ganado" }.second, File(res, "preview_valq.png"))
            save(all.first { it.first == "bitacora-1-dia-limpio" }.second, File(res, "preview_bitacora.png"))
            save(all.first { it.first == "billeflash-1-dentro" }.second, File(res, "preview_billeflash.png"))
            save(all.first { it.first == "focus-2-hojas" }.second, File(res, "preview_focus.png"))
        }
    }

    // ------------------------------------------------------------ Reglas

    private fun fixture(name: String): String = requireNotNull(javaClass.classLoader?.getResource(name)) { name }.readText()

    /** Resúmenes reales generados por buildWidgetPayload de cada app web (datos de ejemplo). */
    @Test
    fun entiendeElResumenRealDeLasApps() {
        val vq = fixture("payload_valq.json")
        assertTrue(WidgetStore.save(ctx, "valq", vq))
        assertFalse("el resumen de Val Q no se guarda como Bitácora", WidgetStore.save(ctx, "bitacora", vq))
        val p = WidgetStore.load(ctx, "valq")
        assertEquals(Mode.ACTIVE, Model.pick(p, LocalDate.parse("2026-11-10")).mode)
        assertEquals(2, Model.pick(p, LocalDate.parse("2026-11-10")).frame?.dayNumber)
        assertEquals(listOf("Dormir", "Rutina", "Gym", "Bloque"), Model.pick(p, LocalDate.parse("2026-11-10")).frame?.core?.map { it.name })
        assertEquals(3, Model.pick(p, LocalDate.parse("2026-11-11")).frame?.dayNumber)
        assertEquals(Mode.STALE, Model.pick(p, LocalDate.parse("2026-11-13")).mode)
        val bt = fixture("payload_bitacora.json")
        assertTrue(WidgetStore.save(ctx, "bitacora", bt))
        assertEquals(1, Model.pick(WidgetStore.load(ctx, "bitacora"), LocalDate.parse("2026-11-10")).frame?.streak)
        assertEquals(listOf(HabitLine(2, 100, 1), HabitLine(1, 100, 0)), Model.pick(WidgetStore.load(ctx, "bitacora"), LocalDate.parse("2026-11-10")).frame?.habits)
        assertFalse(WidgetStore.save(ctx, "valq", "no es un resumen"))
        val now = at("2026-11-10T08:00:00")
        save(onWallpaper(listOf(widgetBitmap("bitacora", now), widgetBitmap("valq", now))), File(out, "real-dia-2.png"))
        // Sin datos y con el último paso de la conexión.
        store("valq", null)
        store("bitacora", null)
        Diag.mark(ctx, "valq", Diag.READY)
        save(onWallpaper(listOf(widgetBitmap("bitacora", now), widgetBitmap("valq", now))), File(out, "vacio-con-diagnostico.png"))
    }


    @Test
    fun eligeElDiaCorrecto() {
        val p = Model.parse(payload("valq", valqFrame(thu, 12, valqPcts, listOf(true, true, true, false), 0, 3, "x"), ahead = listOf(
            valqFrame(thu.plusDays(1), 12, valqPcts.drop(1) + 0, listOf(false, false, false, false), 4, 9, "y"),
            valqFrame(thu.plusDays(2), 0, valqPcts.drop(2) + listOf(0, 0), listOf(false, false, false, false), 4, 9, "z"),
        )))
        assertNotNull(p)
        assertEquals(thu, Model.pick(p, thu).frame?.today)
        assertEquals(Mode.ACTIVE, Model.pick(p, thu.plusDays(1)).mode)
        assertEquals("y", Model.pick(p, thu.plusDays(1)).frame?.phrase)
        assertEquals("z", Model.pick(p, thu.plusDays(2)).frame?.phrase)
        assertEquals(Mode.STALE, Model.pick(p, thu.plusDays(3)).mode)
        assertNull(Model.pick(p, thu.plusDays(3)).frame)
        assertEquals(Mode.EMPTY, Model.pick(null, thu).mode)
        // Modo prueba: la fecha es simulada, se muestra tal cual.
        val test = Model.parse(payload("valq", valqFrame(thu, 3, valqPcts, listOf(true, true, true, false), 0, 3, "x"), test = true))
        assertEquals(thu, Model.pick(test, LocalDate.parse("2026-11-08")).frame?.today)
        // Antes del ciclo.
        val before = Model.parse(payload("valq", valqFrame(LocalDate.parse("2026-11-08"), 0, emptyList(), listOf(false, false, false, false), null, 0, "x")))
        assertEquals(Mode.BEFORE, Model.pick(before, LocalDate.parse("2026-11-08")).mode)
    }

    @Test
    fun cierreDeLaNocheDiceLoQueFalta() {
        val vqDone = Model.pick(Model.parse(payload("valq", valqFrame(thu, 12, valqPcts, listOf(true, true, true, true), 0, 0, "x"))), thu)
        val vqHalf = Model.pick(Model.parse(payload("valq", valqFrame(thu, 12, valqPcts.dropLast(1) + 45, listOf(true, true, false, false), 2, 6, "x"))), thu)
        val btDone = Model.pick(Model.parse(payload("bitacora", bitacoraFrame(thu, 9, List(14) { 100 }, true, 5))), thu)
        val btOpen = Model.pick(Model.parse(payload("bitacora", bitacoraFrame(thu, 9, List(14) { 100 }, false, 5))), thu)
        val before = Model.pick(Model.parse(payload("valq", valqFrame(LocalDate.parse("2026-11-08"), 0, emptyList(), listOf(false, false, false, false), null, 0, "x"))), LocalDate.parse("2026-11-08"))
        val btBefore = Model.pick(Model.parse(payload("bitacora", bitacoraFrame(LocalDate.parse("2026-11-08"), 0, emptyList(), false, 7))), LocalDate.parse("2026-11-08"))

        assertNull("ya anotaste todo", NightCheck.compose(vqDone, btDone))
        assertNull("el ciclo todavía no empieza", NightCheck.compose(before, btBefore))
        val m = NightCheck.compose(vqHalf, btOpen)!!
        assertTrue(m.text, m.text.contains("45 %") && m.text.contains("faltan 2 hábitos"))
        assertTrue(m.text.contains("Bitácora: marca tu día."))
        assertEquals(listOf("valq", "bitacora"), m.pending)
        assertEquals(listOf("bitacora"), NightCheck.compose(vqDone, btOpen)!!.pending)
        // BilleFlash: si no cerraste tu día, lo dice (sin montos).
        val bfOpen = Model.pick(Model.parse(billePayload(billeFrame(thu, 6, listOf(100, 0), 28.0, 46.7, 520.0, 60, null, null))), thu)
        val bfClosed = Model.pick(Model.parse(billePayload(billeFrame(thu, 6, listOf(100, 100), 28.0, 46.7, 520.0, 60, 100, null))), thu)
        val withBf = NightCheck.compose(vqDone, btDone, bfOpen)!!
        assertEquals(listOf("billeflash"), withBf.pending)
        assertTrue(withBf.text, withBf.text.contains("BilleFlash: anota tus gastos"))
        assertFalse(withBf.text, withBf.text.contains("Bs"))
        assertNull("todo listo, también BilleFlash", NightCheck.compose(vqDone, btDone, bfClosed))
        // Sin datos todavía: igual te recuerda.
        assertNotNull(NightCheck.compose(Model.pick(null, thu), Model.pick(null, thu)))
        // Mi Diario ya no está: nada lo menciona.
        assertFalse(m.text.contains("Diario"))

        // El aviso de las 22:00: siempre la rutina de la noche; si falta algo, abajo lo que falta y sus botones.
        assertEquals(Avisos.NIGHT_ROUTINE, Avisos.nightText(null))
        assertEquals(listOf("valq"), Avisos.nightActions(null))
        val full = Avisos.nightText(m)
        assertTrue(full, full.startsWith(Avisos.NIGHT_ROUTINE) && full.contains("Bitácora: marca tu día."))
        assertEquals(listOf("valq", "bitacora"), Avisos.nightActions(m))
        assertEquals(listOf("valq", "bitacora", "billeflash"), Avisos.nightActions(NightCheck.compose(vqHalf, btOpen, bfOpen)))
        assertEquals(listOf("valq", "billeflash"), Avisos.nightActions(withBf))
        // Lo que va en la rutina no tiene nada personal (es igual para cualquiera).
        assertFalse(Avisos.NIGHT_ROUTINE.contains("Bs"))
    }

    /** Bitácora 2.12: sin premios ni cofres; solo la próxima meta de racha. */
    @Test
    fun bitacoraSoloMetaDeRacha() {
        fun line(next: Int?, streak: Int = 9, evening: Boolean = false) =
            WidgetRenderer.bitacoraLine(Model.pick(Model.parse(payload("bitacora", bitacoraFrame(thu, streak, List(14) { 100 }, true, next))), thu), evening)
        assertEquals("Meta: 14 días · faltan 5" to false, line(5))
        assertEquals("¡Llegaste a la meta del ciclo!" to true, line(null, streak = 90))
        assertEquals("Marca tu día antes de dormir" to true, line(5, evening = true))
        listOf(line(5), line(null, 90), line(1, 2)).forEach { (text, _) ->
            assertFalse(text, text.contains("remio") || text.contains("cofre") || text.contains("Cofre"))
        }
        // Hasta 10 hábitos llegan al widget.
        val ten = Model.pick(Model.parse(payload("bitacora", bitacoraFrame(thu, 9, List(14) { 100 }, false, 5, habits = tenHabits))), thu)
        assertEquals(10, ten.frame?.habits?.size)
        // Un color distinto para cada uno, y ninguno igual al rojo de la caída.
        val pal = Palettes.of("bitacora", "verde")
        assertEquals(10, pal.habits.distinct().size)
        assertFalse(pal.habits.contains(pal.fail))
    }

    @Test
    fun billeFlashCambiaDeDiaALas4() {
        assertEquals(LocalDate.parse("2026-11-27"), WidgetRenderer.billeFlashDay(at("2026-11-27T00:00:00")))
        assertEquals(LocalDate.parse("2026-11-26"), WidgetRenderer.billeFlashDay(at("2026-11-26T23:59:00")))
        assertEquals(LocalDate.parse("2026-11-27"), WidgetRenderer.billeFlashDay(at("2026-11-27T04:00:00")))
        val f = Model.parse(billePayload(billeFrame(thu, 6, listOf(100), 28.0, 46.7, 520.5, 60, null, "Cobrar a Ana hoy")))!!.frames.first()
        assertEquals(28.0, f.spent!!, 0.001)
        assertEquals("Cobrar a Ana hoy", f.urgent)
        assertNull(f.closedPct)
        assertEquals("Bs 46,7", Texts.bs(46.67))
        assertEquals("Bs 1.250", Texts.bs(1250.0))
        assertEquals(4.5, f.antojos!!, 0.001)
        assertEquals("⭐ Fondo: 30 % · Bs 150 de 500", WidgetRenderer.goalLine(f.saveGoal!!))
        assertEquals("⭐ Tu meta: 30 %", WidgetRenderer.goalLine(GoalLine(30, null, null, null)))
    }

    @Test
    fun horasDelReloj() {
        assertEquals(at("2026-11-26T21:00:00"), Ticker.nextTick(at("2026-11-26T18:40:00")))
        assertEquals(at("2026-11-27T00:00:30"), Ticker.nextTick(at("2026-11-26T21:00:00")))
        assertEquals("S/ 2,7", Texts.money(2.7, "PEN"))
        assertEquals("Bs 28", Texts.money(28.0, "BOB"))
    }
}
