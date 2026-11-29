package io.github.jcoronadoccorimanya08.rachas

import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.os.Bundle
import android.widget.RemoteViews
import java.time.LocalDate
import java.time.ZonedDateTime

/**
 * «Todo en uno» (3.13): una fila por app con lo de hoy. Usa los mismos resúmenes que los otros widgets (solo lo
 * que cada app ya manda): Bitácora solo números, Mi Diario nunca lo que escribes y BilleFlash sin montos en modo
 * discreto. Cada fila abre su app.
 */
object Todo {
    data class Row(val app: String, val value: String, val done: Boolean)

    private val ORDER = listOf("valq", "bitacora", "billeflash", "focusflow", "midiario")

    private fun waiting(s: Shown, app: String): Row? = when (s.mode) {
        Mode.EMPTY -> Row(app, "Ábrela desde Rachas", false)
        Mode.STALE -> Row(app, "Ábrela para ponerte al día", false)
        Mode.BEFORE -> Row(app, s.frame?.start?.let { "Empieza el ${Texts.date(it)}" } ?: "Por empezar", false)
        Mode.FINISHED -> Row(app, "Ciclo completo", true)
        Mode.ACTIVE -> if (s.frame == null) Row(app, "—", false) else null
    }

    fun valq(s: Shown): Row = waiting(s, "valq") ?: s.frame!!.let { f ->
        val how = when {
            f.todayWon -> "ganado ✓"
            f.need != null -> if (f.need == 1) "falta 1" else "faltan ${f.need}"
            else -> "anota tu día"
        }
        Row("valq", "${f.todayPct} % · $how · 🔥 ${f.streak}", f.todayWon)
    }

    fun bitacora(s: Shown): Row = waiting(s, "bitacora") ?: s.frame!!.let { f ->
        Row("bitacora", "racha ${Texts.days(f.streak)} · ${if (f.todayDone == true) "hoy ✓" else "marca hoy"}", f.todayDone == true)
    }

    fun billeflash(s: Shown): Row = waiting(s, "billeflash") ?: s.frame!!.let { f ->
        val cur = s.payload?.cur ?: "BOB"
        val discreet = s.payload?.discreet == true
        val left = if (!discreet) f.available?.let { "quedan ${Texts.money(it, cur)}" } else null
        val closed = f.closedPct != null
        Row("billeflash", "${left ?: "${f.usePct} % del límite"}${if (closed) " · cerrado ✓" else ""}", closed)
    }

    fun focus(s: Shown): Row = waiting(s, "focusflow") ?: s.frame!!.let { f ->
        val min = f.focusMin ?: 0
        val goal = f.focusGoal ?: 0
        val ok = goal in 1..min
        Row("focusflow", "${Texts.minutes(min)}${f.treeLabel?.let { " · ${it.lowercase()}" } ?: ""}${if (ok) " ✓" else ""}", ok)
    }

    fun diario(s: Shown): Row = waiting(s, "midiario") ?: s.frame!!.let { f ->
        val done = f.closedPct != null
        Row("midiario", "racha ${Texts.days(f.streak)} · ${if (done) "escrito ✓" else "escribe hoy"}", done)
    }

    fun rows(context: Context, today: LocalDate): List<Row> {
        fun shown(app: String) = Model.pick(WidgetStore.load(context, app)?.takeIf { it.app == app && !it.test }, today)
        return listOf(valq(shown("valq")), bitacora(shown("bitacora")), billeflash(shown("billeflash")), focus(shown("focusflow")), diario(shown("midiario")))
    }

    private fun rowId(app: String) = when (app) {
        "valq" -> R.id.todo_row_valq
        "bitacora" -> R.id.todo_row_bitacora
        "billeflash" -> R.id.todo_row_billeflash
        "focusflow" -> R.id.todo_row_focusflow
        else -> R.id.todo_row_midiario
    }

    private fun valId(app: String) = when (app) {
        "valq" -> R.id.todo_val_valq
        "bitacora" -> R.id.todo_val_bitacora
        "billeflash" -> R.id.todo_val_billeflash
        "focusflow" -> R.id.todo_val_focusflow
        else -> R.id.todo_val_midiario
    }

    fun render(context: Context, now: ZonedDateTime = ZonedDateTime.now(LA_PAZ)): RemoteViews {
        val views = RemoteViews(context.packageName, R.layout.widget_todo)
        views.setTextViewText(R.id.todo_title, "Todo en uno · ${Texts.date(now.toLocalDate())}")
        views.setOnClickPendingIntent(android.R.id.background, WidgetRenderer.open(context, "valq", urge = false))
        for (r in rows(context, now.toLocalDate())) {
            views.setTextViewText(valId(r.app), r.value)
            views.setTextColor(valId(r.app), if (r.done) 0xFF2EE6A8.toInt() else 0xFFA0ABBB.toInt())
            views.setOnClickPendingIntent(rowId(r.app), WidgetRenderer.open(context, r.app, urge = false))
        }
        return views
    }

    fun ids(context: Context): IntArray = try {
        AppWidgetManager.getInstance(context)?.getAppWidgetIds(ComponentName(context, TodoWidget::class.java)) ?: IntArray(0)
    } catch (_: Exception) {
        IntArray(0)
    }

    init {
        check(ORDER.size == 5)
    }
}

class TodoWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        for (id in ids) update(context, manager, id)
        Ticker.scheduleAll(context)
    }

    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, newOptions: Bundle?) {
        update(context, manager, id)
    }

    companion object {
        private fun update(context: Context, manager: AppWidgetManager, id: Int) {
            val views = try {
                Todo.render(context)
            } catch (_: Throwable) {
                RemoteViews(context.packageName, R.layout.widget_todo)
            }
            manager.updateAppWidget(id, views)
        }

        fun updateAll(context: Context) {
            val manager = AppWidgetManager.getInstance(context) ?: return
            Todo.ids(context).forEach { update(context, manager, it) }
        }
    }
}
