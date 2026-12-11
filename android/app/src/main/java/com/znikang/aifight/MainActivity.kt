package com.znikang.aifight

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import java.io.IOException

/**
 * 整個 App 只有一個全螢幕 WebView。遊戲網頁由內建的 [GameServer] 以 http://127.0.0.1:埠/ 提供，
 * 同一個伺服器也讓區網上的其他手機用瀏覽器連進來對戰，所以這支手機按「開房對戰」就是房主。
 */
class MainActivity : Activity() {
    private var server: GameServer? = null
    private lateinit var web: WebView

    @SuppressLint("SetJavaScriptEnabled")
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

    override fun onPause() { super.onPause(); web.onPause() }
    override fun onResume() { super.onResume(); web.onResume() }

    override fun onDestroy() {
        server?.stop()
        web.destroy()
        super.onDestroy()
    }
}
