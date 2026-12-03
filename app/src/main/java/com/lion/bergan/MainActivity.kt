package com.lion.bergan

import android.os.Bundle
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private const val BASE = "https://lion-bergan-backend.onrender.com"
private val Ink = Color(0xFF101827)
private val Panel = Color(0xFF1B2638)
private val Accent = Color(0xFF53D6B3)
private val Muted = Color(0xFF9EACC0)

data class Game(val id:String, val home:String, val away:String, val league:String, val sport:String, val start:String, val status:String)

class MainActivity : ComponentActivity() {
    private var speaker: TextToSpeech? = null
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        speaker = TextToSpeech(this) { state ->
            if (state == TextToSpeech.SUCCESS) {
                speaker?.language = Locale.US
                speaker?.voices?.firstOrNull { it.locale.language == "en" && it.name.contains("female", true) }?.let { speaker?.voice = it }
            }
        }
        setContent { LionSportsScreen(::speak) }
    }
    private fun speak(message:String) { speaker?.speak(message, TextToSpeech.QUEUE_FLUSH, null, "lion-voice") }
    override fun onDestroy() { speaker?.stop(); speaker?.shutdown(); super.onDestroy() }
}

@Composable
private fun LionSportsScreen(speak:(String)->Unit) {
    val scope = rememberCoroutineScope()
    var games by remember { mutableStateOf(emptyList<Game>()) }
    var selected by remember { mutableStateOf(setOf<String>()) }
    var status by remember { mutableStateOf("Connecting to BERGAN…") }
    var market by remember { mutableStateOf("Moneyline") }
    var sportFilter by remember { mutableStateOf("All") }
    var busy by remember { mutableStateOf(false) }
    var page by remember { mutableStateOf("BOARD") }
    val today = LocalDate.now(ZoneId.systemDefault()).format(DateTimeFormatter.BASIC_ISO_DATE)
    val visibleGames = games.filter { sportFilter == "All" || it.sport.equals(sportFilter, true) }

    fun loadGames() {
        busy = true
        status = "Refreshing today's fixtures…"
        scope.launch {
            try {
                val payload = withContext(Dispatchers.IO) { getJson("/api/v1/broadcasts/events?date=$today&limit=300") }
                val arr = payload.optJSONArray("events")
                val loaded = mutableListOf<Game>()
                if (arr != null) for (i in 0 until arr.length()) {
                    val e = arr.optJSONObject(i) ?: continue
                    val home = e.optString("home_team").takeIf { it.isNotBlank() && it != "null" } ?: continue
                    val away = e.optString("away_team").takeIf { it.isNotBlank() && it != "null" } ?: continue
                    val id = e.optString("event_id", "$away-$home-$i")
                    loaded.add(Game(id, home, away, e.optString("league"), e.optString("sport"), e.optString("start_time"), e.optString("status")))
                }
                games = loaded
                status = if (loaded.isEmpty()) "No fixtures returned for today by the connected scoreboard provider." else "${loaded.size} fixtures • ESPN scoreboard • refreshed now"
            } catch (ex:Exception) {
                status = "Scoreboard unavailable: ${ex.message ?: "network error"}"
            } finally { busy = false }
        }
    }
    LaunchedEffect(Unit) { loadGames() }

    MaterialTheme(colorScheme = darkColorScheme(
        primary = Accent, secondary = Accent, background = Ink, surface = Panel,
        onPrimary = Ink, onBackground = Color.White, onSurface = Color.White
    )) {
        Scaffold(containerColor = Ink, bottomBar = {
            NavigationBar(containerColor = Panel) {
                listOf("BOARD", "PICKS", "SLIP").forEach { tab ->
                    NavigationBarItem(selected = page == tab, onClick = { page = tab },
                        icon = { Text(when(tab) { "BOARD" -> "▦"; "PICKS" -> "◎"; else -> "▤" }) },
                        label = { Text(tab) })
                }
            }
        }) { padding ->
            LazyColumn(
                modifier = Modifier.fillMaxSize().padding(padding).padding(horizontal = 18.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
                contentPadding = PaddingValues(top = 18.dp, bottom = 24.dp)
            ) {
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Column {
                            Text("LION", style = MaterialTheme.typography.headlineLarge, color = Accent)
                            Text("SPORTS INTELLIGENCE", style = MaterialTheme.typography.labelMedium, color = Muted)
                        }
                        Text(today, color = Muted, style = MaterialTheme.typography.labelLarge)
                    }
                }
                item {
                    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("BERGAN • DAILY BOARD", color = Accent, style = MaterialTheme.typography.labelLarge)
                            Text(status, style = MaterialTheme.typography.bodyMedium)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Button(onClick = { loadGames() }, enabled = !busy) { Text(if (busy) "Refreshing…" else "Refresh board") }
                                OutlinedButton(onClick = { speak("LION daily sports board. $status") }) { Text("Hear status") }
                            }
                        }
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("All", "football", "hockey", "basketball").forEach { f ->
                            FilterChip(selected = sportFilter.equals(f, true), onClick = { sportFilter = f },
                                label = { Text(if (f == "All") f else f.replaceFirstChar { it.uppercase() }) })
                        }
                    }
                }
                if (page == "BOARD") {
                    item {
                        Text("TODAY'S MATCHUPS", style = MaterialTheme.typography.titleLarge)
                        Text("Choose a side to add it to your watchlist. Confirm starting lineups and odds with the sportsbook before wagering.", color = Muted, style = MaterialTheme.typography.bodySmall)
                    }
                    items(visibleGames, key = { it.id }) { game ->
                        Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
                            Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(game.league.uppercase(), color = Accent, style = MaterialTheme.typography.labelMedium)
                                    Text(game.status, color = Muted, style = MaterialTheme.typography.labelSmall)
                                }
                                Text(game.away + "   @   " + game.home, style = MaterialTheme.typography.titleMedium)
                                Text(game.start, color = Muted, style = MaterialTheme.typography.bodySmall)
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    listOf("away" to game.away, "home" to game.home).forEach { (side, team) ->
                                        val key = game.id + ":" + side
                                        val chosen = selected.contains(key)
                                        OutlinedButton(onClick = {
                                            selected = if (chosen) selected - key else selected + key
                                        }, modifier = Modifier.weight(1f)) {
                                            Text((if (chosen) "✓ " else "+ ") + team, maxLines = 1)
                                        }
                                    }
                                }
                                Text("Odds / confirmed starters: provider data not yet connected", color = Muted, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                    if (visibleGames.isEmpty()) item {
                        Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                            Text("No games to display for this filter and date.", Modifier.padding(18.dp), color = Muted)
                        }
                    }
                } else if (page == "PICKS") {
                    item {
                        Text("PICK ANALYSIS", style = MaterialTheme.typography.titleLarge)
                        Text("Markets available in the pick builder. No fabricated win percentages: model forecasts require verified odds, lineups, injuries, and historical data.", color = Muted)
                    }
                    item {
                        listOf("Moneyline", "Spread", "Total points / goals", "Player points").forEach { label ->
                            Card(Modifier.fillMaxWidth().padding(vertical = 3.dp), colors = CardDefaults.cardColors(containerColor = Panel)) {
                                Row(Modifier.padding(14.dp).fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(label)
                                    Text("Awaiting verified feed", color = Muted, style = MaterialTheme.typography.labelSmall)
                                }
                            }
                        }
                    }
                    item { Button(onClick = { page = "SLIP" }) { Text("Open my pick slip") } }
                } else {
                    item {
                        Text("MY PICK SLIP", style = MaterialTheme.typography.titleLarge)
                        Text("${selected.size} selected sides • $market", color = Muted)
                    }
                    item {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf("Moneyline", "Spread", "Total").forEach { option ->
                                FilterChip(selected = market == option, onClick = { market = option }, label = { Text(option) })
                            }
                        }
                    }
                    items(selected.toList()) { key ->
                        val bits = key.split(":")
                        val game = games.firstOrNull { it.id == bits[0] }
                        val team = if (game == null) key else if (bits.getOrNull(1) == "away") game.away else game.home
                        Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                            Row(Modifier.fillMaxWidth().padding(14.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                                Text(team)
                                TextButton(onClick = { selected = selected - key }) { Text("Remove") }
                            }
                        }
                    }
                    item {
                        Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("BET REVIEW", color = Accent, style = MaterialTheme.typography.titleMedium)
                                Text("Stake: enter only after odds and bankroll checks are available.")
                                Text("Win probability: not published without a calibrated model.")
                                Text("Parlay size: ${selected.size} legs selected. Each additional leg increases combined risk.")
                                Button(onClick = {
                                    val teams = selected.mapNotNull { key ->
                                        val p = key.split(":")
                                        games.firstOrNull { it.id == p[0] }?.let { if (p.getOrNull(1) == "away") it.away else it.home }
                                    }
                                    speak(if (teams.isEmpty()) "Your pick slip is empty." else "Your $market watchlist contains: ${teams.joinToString(", ")}. Current verified odds, win probability, and recommended stake are not available.")
                                }, modifier = Modifier.fillMaxWidth()) { Text("Read picks aloud") }
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun getJson(path:String):JSONObject {
    val c = (URL(BASE + path).openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"; connectTimeout = 15000; readTimeout = 30000
        setRequestProperty("Accept", "application/json")
    }
    try {
        val code = c.responseCode
        val stream = if (code in 200..299) c.inputStream else c.errorStream
        val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
        if (code !in 200..299) error("HTTP $code")
        return JSONObject(body)
    } finally { c.disconnect() }
}
