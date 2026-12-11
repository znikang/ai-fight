package com.znikang.aifight

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import org.json.JSONObject
import java.io.IOException

/**
 * 整個 App 只有一個全螢幕 WebView。遊戲網頁由內建的 [GameServer] 以 http://127.0.0.1:埠/ 提供，
 * 同一個伺服器也讓區網上的其他手機用瀏覽器連進來對戰，所以這支手機按「開房對戰」就是房主。
 */
private const val REQ_HOTSPOT = 41

class MainActivity : Activity() {
    private var server: GameServer? = null
    private lateinit var web: WebView
    private val hotspot by lazy { Hotspot(this) }
    private var lastHotspot: JSONObject? = null

    /** 網頁呼叫的入口（window.AndroidHost）。只有 App 自己的 WebView 有，從瀏覽器連進來的對手沒有。 */
    inner class Bridge {
        @JavascriptInterface fun startHotspot() { runOnUiThread { askHotspot() } }
        @JavascriptInterface fun scanQr() { runOnUiThread { scanQrCode() } }
        @JavascriptInterface fun exitApp() { runOnUiThread { finish() } }
        @JavascriptInterface fun stopHotspot() { runOnUiThread { hotspot.stop(); lastHotspot = null } }
    }

    @SuppressLint("SetJavaScriptEnabled")
    // 開 Google 的 QR code 掃描畫面（不需要相機權限），把掃到的文字交給網頁的 onQrScanned
    private fun scanQrCode() {
        val opts = GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).enableAutoZoom().build()
        GmsBarcodeScanning.getClient(this, opts).startScan()
            .addOnSuccessListener { b -> qrResult(b.rawValue ?: "", null) }
            .addOnCanceledListener { qrResult("", null) }
            .addOnFailureListener { qrResult("", "無法開啟掃描畫面，請確認手機有 Google Play 服務，或改用相機掃 QR code 在瀏覽器加入。") }
    }

    private fun qrResult(text: String, error: String?) {
        val err = if (error == null) "null" else JSONObject.quote(error)
        web.evaluateJavascript("window.onQrScanned && window.onQrScanned(${JSONObject.quote(text)}, $err)", null)
    }

    // 返回鍵：對戰中或開房畫面先回主選單，已經在主選單才結束 App
    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        web.evaluateJavascript("!!(window.onAppBack && window.onAppBack())") { handled -> if (handled != "true") finish() }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        web = WebView(this).apply {
            setBackgroundColor(Color.rgb(0x1b, 0x1d, 0x1f))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false
            settings.setSupportZoom(false)
            overScrollMode = View.OVER_SCROLL_NEVER
            webViewClient = WebViewClient()
            webChromeClient = WebChromeClient()
        }
        web.addJavascriptInterface(Bridge(), "AndroidHost")
        setContentView(web)
        hideSystemBars()

        val s = GameServer(GameServer.Files { path ->
            try { assets.open(path).use { it.readBytes() } } catch (e: IOException) { null }
        })
        server = s
        // 開埠不能在主執行緒做
        Thread {
            val port = try { s.start(8080) } catch (e: IOException) { -1 }
            runOnUiThread {
                if (port > 0) web.loadUrl("http://127.0.0.1:$port/")
                else web.loadData("<h3 style='color:#fff;font-family:sans-serif'>無法啟動內建伺服器</h3>", "text/html", "utf-8")
            }
        }.start()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) hideSystemBars()
    }

    @Suppress("DEPRECATION")
    private fun hideSystemBars() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.insetsController?.let {
                it.hide(WindowInsets.Type.systemBars())
                it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            window.decorView.systemUiVisibility = (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                or View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                or View.SYSTEM_UI_FLAG_LAYOUT_STABLE or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION)
        }
    }

    // ---- 手機熱點 ----
    private fun hotspotPerms(): Array<String> =
        if (Build.VERSION.SDK_INT >= 33) arrayOf(Manifest.permission.NEARBY_WIFI_DEVICES)
        else arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)

    private fun askHotspot() {
        val need = hotspotPerms().filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (need.isEmpty()) openHotspot() else requestPermissions(need.toTypedArray(), REQ_HOTSPOT)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != REQ_HOTSPOT) return
        if (grantResults.isNotEmpty() && grantResults.all { it == PackageManager.PERMISSION_GRANTED }) openHotspot()
        else hotspotResult(JSONObject().put("ok", false).put("error", "沒有權限，無法開熱點"))
    }

    private fun openHotspot() {
        val last = lastHotspot
        if (hotspot.active && last != null) { hotspotResult(last); return }
        hotspot.start(
            onReady = { ssid, pass, sec ->
                val o = JSONObject().put("ok", true).put("ssid", ssid).put("pass", pass).put("security", sec)
                lastHotspot = o
                hotspotResult(o)
            },
            onFail = { msg -> hotspotResult(JSONObject().put("ok", false).put("error", msg)) },
        )
    }

    /** 把結果交給網頁的 window.onHotspot(...)。JSONObject 轉出的字串可以直接當 JavaScript 的物件。 */
    private fun hotspotResult(o: JSONObject) {
        runOnUiThread { web.evaluateJavascript("window.onHotspot && window.onHotspot($o)", null) }
    }

    override fun onPause() { super.onPause(); web.onPause() }
    override fun onResume() { super.onResume(); web.onResume() }

    override fun onDestroy() {
        hotspot.stop()
        server?.stop()
        web.destroy()
        super.onDestroy()
    }
}
