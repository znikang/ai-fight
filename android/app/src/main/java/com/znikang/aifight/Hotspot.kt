package com.znikang.aifight

import android.content.Context
import android.net.wifi.SoftApConfiguration
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Handler
import android.os.Looper

/** 房主端：用 LocalOnlyHotspot 開一個只給這場對戰用的手機熱點（沒有網際網路）。 */
class Hotspot(context: Context) {
    private val wm = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
    private var reservation: WifiManager.LocalOnlyHotspotReservation? = null

    /** [onReady] 會拿到熱點名稱、密碼，以及加密方式（"wpa2" 或 "sae"）。 */
    fun start(onReady: (String, String, String) -> Unit, onFail: (String) -> Unit) {
        if (reservation != null) return
        try {
            wm.startLocalOnlyHotspot(object : WifiManager.LocalOnlyHotspotCallback() {
                override fun onStarted(r: WifiManager.LocalOnlyHotspotReservation) {
                    reservation = r
                    if (Build.VERSION.SDK_INT >= 30) {
                        val c = r.softApConfiguration
                        val ssid = if (Build.VERSION.SDK_INT >= 33) c.wifiSsid?.toString()?.trim('"')
                        else @Suppress("DEPRECATION") c.ssid
                        val sae = c.securityType == SoftApConfiguration.SECURITY_TYPE_WPA3_SAE
                        onReady(ssid ?: "", c.passphrase ?: "", if (sae) "sae" else "wpa2")
                    } else {
                        @Suppress("DEPRECATION") val c = r.wifiConfiguration
                        @Suppress("DEPRECATION")
                        onReady(c?.SSID?.trim('"') ?: "", c?.preSharedKey?.trim('"') ?: "", "wpa2")
                    }
                }
                override fun onFailed(reason: Int) {
                    onFail(when (reason) {
                        ERROR_INCOMPATIBLE_MODE -> "請先關掉手機的「個人熱點／網路共用」再試一次"
                        ERROR_TETHERING_DISALLOWED -> "這支手機不允許開熱點"
                        ERROR_NO_CHANNEL -> "找不到可用的 Wi-Fi 頻道，請稍後再試"
                        else -> "開熱點失敗（代碼 $reason）"
                    })
                }
                override fun onStopped() { reservation = null }
            }, Handler(Looper.getMainLooper()))
        } catch (e: SecurityException) {
            onFail("需要權限才能開熱點" + if (Build.VERSION.SDK_INT < 33) "，並請打開手機的「定位」" else "")
        } catch (e: IllegalStateException) {
            onFail("熱點已經在開啟中")
        }
    }

    val active get() = reservation != null

    fun stop() { runCatching { reservation?.close() }; reservation = null }
}
