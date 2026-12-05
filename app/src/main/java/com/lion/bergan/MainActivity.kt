package com.lion.bergan

import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.webkit.WebView
import android.webkit.WebViewClient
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
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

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
    var signalBusy by remember { mutableStateOf(false) }
    var signalLabel by remember { mutableStateOf("CHECKING") }
    var signalDetail by remember { mutableStateOf("Checking backend and provider routes…") }
    var page by remember { mutableStateOf("BOARD") }
    val today = LocalDate.now(ZoneId.systemDefault()).format(DateTimeFormatter.BASIC_ISO_DATE)
    val visibleGames = games.filter { sportFilter == "All" || it.sport.equals(sportFilter, true) }

    fun refreshSignal() {
        if (signalBusy) return
        signalBusy = true
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    coroutineScope {
                        val signalJob = async { LionSignalEngine.readConnectionSignal() }
                        val providersJob = async { LionSignalEngine.readProviderHealth() }
                        signalJob.await() to providersJob.await()
                    }
                }
                val signal = result.first
                val providers = result.second
                val connectedRoutes = signal.optInt("connected_count", 0)
                val totalRoutes = signal.optInt("probe_count", 0)
                val connectedProviders = providers.optInt("connected_count", 0)
                val totalProviders = providers.optInt("provider_count", 0)
                val missingKeys = providers.optJSONArray("providers")?.let { list ->
                    (0 until list.length()).count { i ->
                        list.optJSONObject(i)?.optString("status") == "MISSING_CREDENTIALS"
                    }
                } ?: 0
                signalLabel = signal.optString("signal", "UNKNOWN")
                signalDetail = "$connectedRoutes/$totalRoutes network paths • $connectedProviders/$totalProviders providers responding" +
                    if (missingKeys > 0) " • $missingKeys need API credentials" else ""
            } catch (ex: Exception) {
                signalLabel = "DEGRADED"
                signalDetail = "Connection check failed: " + (ex.message ?: "network error")
            } finally {
                signalBusy = false
            }
        }
    }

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
    LaunchedEffect(Unit) {
        loadGames()
        refreshSignal()
    }

    MaterialTheme(colorScheme = darkColorScheme(
        primary = Accent, secondary = Accent, background = Ink, surface = Panel,
        onPrimary = Ink, onBackground = Color.White, onSurface = Color.White
    )) {
        Scaffold(containerColor = Ink, bottomBar = {
            NavigationBar(containerColor = Panel) {
                listOf("BOARD", "PICKS", "SLIP", "LAB").forEach { tab ->
                    NavigationBarItem(selected = page == tab, onClick = { page = tab },
                        icon = { Text(when(tab) { "BOARD" -> "▦"; "PICKS" -> "◎"; "SLIP" -> "▤"; else -> "◈" }) },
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
                            Text("LION CONNECTION SIGNAL • $signalLabel", color = if (signalLabel == "STRONG") Accent else Muted,
                                style = MaterialTheme.typography.labelLarge)
                            Text(signalDetail, style = MaterialTheme.typography.bodySmall, color = Muted)
                            OutlinedButton(onClick = { refreshSignal() }, enabled = !signalBusy) {
                                Text(if (signalBusy) "Testing connections…" else "Test all connections")
                            }
                        }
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
                } else if (page == "SLIP") {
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
                } else {
                    item { PregameLabEmbed() }
                }
            }
        }
    }
}

@Composable
private fun PregameLabEmbed() {
    var ownerKey by remember { mutableStateOf("") }
    var webView by remember { mutableStateOf<WebView?>(null) }
    var message by remember { mutableStateOf("Enter your private BERGAN owner key to open the blind-prediction workspace.") }

    Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("PREGAME BLIND INTELLIGENCE LAB", color = Accent, style = MaterialTheme.typography.titleLarge)
        Text(
            "Historical picks are made from a pregame-only evidence snapshot. The evaluator reveals outcomes only after a pick is locked.",
            color = Muted,
            style = MaterialTheme.typography.bodySmall
        )
        OutlinedTextField(
            value = ownerKey,
            onValueChange = { ownerKey = it },
            label = { Text("Private BERGAN owner key") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        Button(
            onClick = {
                val keyForSession = ownerKey.trim()
                if (keyForSession.isBlank()) {
                    message = "Enter the owner key first."
                } else {
                    message = "Opening the private lab…"
                    webView?.let { view ->
                        view.settings.javaScriptEnabled = true
                        view.settings.domStorageEnabled = true
                        view.webViewClient = object : WebViewClient() {
                            override fun onPageFinished(view: WebView, url: String) {
                                val quoted = JSONObject.quote(keyForSession)
                                val script = "document.getElementById('api').value=window.location.origin;" +
                                    "document.getElementById('key').value=$quoted;" +
                                    "sessionStorage.setItem('lion_api',window.location.origin);" +
                                    "sessionStorage.setItem('lion_key',$quoted);" +
                                    "document.getElementById('connect').click();"
                                view.evaluateJavascript(script, null)
                                message = "Private lab loaded. Your key is held in this WebView session."
                            }
                        }
                        view.loadUrl(
                            LionSignalEngine.BASE_URL + "/api/v1/internal-labs/ui",
                            mapOf("X-LION-OWNER-KEY" to keyForSession)
                        )
                        ownerKey = ""
                    }
                }
            },
            modifier = Modifier.fillMaxWidth()
        ) { Text("Open private lab") }
        Text(message, color = Muted, style = MaterialTheme.typography.bodySmall)
        AndroidView(
            factory = { context ->
                WebView(context).apply {
                    settings.javaScriptEnabled = true
                    settings.domStorageEnabled = true
                    settings.allowFileAccess = false
                    settings.allowContentAccess = false
                    webView = this
                }
            },
            modifier = Modifier.fillMaxWidth().height(900.dp)
        )
    }
}

private fun getJson(path:String): JSONObject = LionSignalEngine.getJson(path)
