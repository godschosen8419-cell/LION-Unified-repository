package com.lion.bergan

import android.os.Bundle
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

private const val BASE = "https://lion-bergan-backend.onrender.com"

data class Game(val id:String, val home:String, val away:String, val league:String, val start:String, val status:String)

class MainActivity : ComponentActivity() {
    private var speaker: TextToSpeech? = null
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        speaker = TextToSpeech(this) { status ->
            if (status == TextToSpeech.SUCCESS) {
                speaker?.language = Locale.US
                val female = speaker?.voices?.firstOrNull {
                    it.locale.language == "en" && (it.name.contains("female", true) || it.name.contains("sfg", true))
                }
                if (female != null) speaker?.voice = female
            }
        }
        setContent { LionSportsScreen(::speak) }
    }
    private fun speak(message:String) {
        speaker?.speak(message, TextToSpeech.QUEUE_FLUSH, null, "lion-voice")
    }
    override fun onDestroy() {
        speaker?.stop()
        speaker?.shutdown()
        super.onDestroy()
    }
}

@Composable
private fun LionSportsScreen(speak:(String)->Unit) {
    val scope = rememberCoroutineScope()
    var games by remember { mutableStateOf(emptyList<Game>()) }
    var selected by remember { mutableStateOf(setOf<String>()) }
    var status by remember { mutableStateOf("Connecting to BERGAN…") }
    var market by remember { mutableStateOf("Moneyline") }
    var busy by remember { mutableStateOf(false) }

    fun loadGames() {
        busy = true
        scope.launch {
            try {
                val payload = withContext(Dispatchers.IO) { getJson("/api/v1/broadcasts/events") }
                val arr = payload.optJSONArray("events")
                val loaded = mutableListOf<Game>()
                if (arr != null) for (i in 0 until arr.length()) {
                    val e = arr.optJSONObject(i) ?: continue
                    val home = e.optString("home_team", e.optString("homeTeam", "Home team"))
                    val away = e.optString("away_team", e.optString("awayTeam", "Away team"))
                    val id = e.optString("event_id", e.optString("id", "$away-$home-$i"))
                    loaded.add(Game(id, home, away, e.optString("league", ""), e.optString("start_time", ""), e.optString("status", "Scheduled")))
                }
                games = loaded
                status = if (loaded.isEmpty()) "No games returned by the connected scoreboard feed." else "Loaded ${loaded.size} games from BERGAN."
            } catch (ex:Exception) {
                status = "BERGAN feed unavailable: ${ex.message ?: "network error"}"
            } finally { busy = false }
        }
    }

    LaunchedEffect(Unit) { loadGames() }

    MaterialTheme {
        Scaffold { padding ->
            LazyColumn(
                modifier = Modifier.fillMaxSize().padding(padding).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                item {
                    Text("LION SPORTS", style = MaterialTheme.typography.headlineMedium)
                    Text("BERGAN intelligence • Live scoreboard & picks")
                    Text(status, style = MaterialTheme.typography.bodySmall)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { loadGames() }, enabled = !busy) { Text(if (busy) "Loading…" else "Refresh games") }
                        OutlinedButton(onClick = {
                            val count = selected.size
                            speak(if (count == 0) "No teams selected yet." else "You have selected $count teams for your $market watchlist. These are your selections, not verified betting recommendations.")
                        }) { Text("Speak picks") }
                    }
                }
                item {
                    Text("BET MARKET", style = MaterialTheme.typography.titleMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("Moneyline", "Spread", "Total").forEach { option ->
                            FilterChip(selected = market == option, onClick = { market = option }, label = { Text(option) })
                        }
                    }
                }
                item {
                    Text("GAME BOARD", style = MaterialTheme.typography.titleLarge)
                    Text("Select the team you want to track. Lineups and odds appear only when the data provider supplies them.")
                }
                items(games, key = { it.id }) { game ->
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(game.league.ifBlank { "Game" }, style = MaterialTheme.typography.labelMedium)
                            Text(game.away + "  @  " + game.home, style = MaterialTheme.typography.titleMedium)
                            Text(listOf(game.start, game.status).filter { it.isNotBlank() }.joinToString(" • "))
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                val awayChosen = selected.contains(game.id + ":away")
                                val homeChosen = selected.contains(game.id + ":home")
                                OutlinedButton(onClick = {
                                    selected = if (awayChosen) selected - (game.id + ":away") else selected + (game.id + ":away")
                                }) { Text((if (awayChosen) "✓ " else "") + game.away) }
                                OutlinedButton(onClick = {
                                    selected = if (homeChosen) selected - (game.id + ":home") else selected + (game.id + ":home")
                                }) { Text((if (homeChosen) "✓ " else "") + game.home) }
                            }
                            Text("Win probability: unavailable until a calibrated forecast is supplied.", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text("YOUR PICK SLIP", style = MaterialTheme.typography.titleLarge)
                            Text("Market: $market")
                            Text("Selected teams: ${selected.size}")
                            Text("Stake sizing: not calculated. No bankroll or validated edge model is connected.")
                            Text("No automatic bet placement. Review every wager yourself.")
                            Button(onClick = {
                                val spoken = if (selected.isEmpty()) "Your pick slip is empty." else "Your current $market selections are " + selected.mapNotNull { key ->
                                    val parts = key.split(":")
                                    val g = games.firstOrNull { it.id == parts[0] }
                                    if (g == null) null else if (parts.getOrNull(1) == "away") g.away else g.home
                                }.joinToString(", ") + ". No verified win percentages or stake recommendations are available yet."
                                speak(spoken)
                            }) { Text("Read pick slip aloud") }
                        }
                    }
                }
            }
        }
    }
}

private fun getJson(path:String):JSONObject {
    val c = (URL(BASE + path).openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        connectTimeout = 15000
        readTimeout = 30000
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
