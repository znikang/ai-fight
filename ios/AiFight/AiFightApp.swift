import SwiftUI
import WebKit

/// 整個 App 只有一個全螢幕 WKWebView。遊戲網頁由內建的 GameServer 以 http://127.0.0.1:埠/ 提供，
/// 同一個伺服器也讓區網上的其他手機用瀏覽器連進來對戰，所以這支手機按「開房對戰」就是房主。
@main
struct AiFightApp: App {
    @StateObject private var game = GameHost()
    @Environment(\.scenePhase) private var scenePhase
    #if DEBUG
    @UIApplicationDelegateAdaptor(ShotDelegate.self) private var shotDelegate
    #endif

    var body: some Scene {
        WindowGroup {
            GameWebView(host: game)
                .ignoresSafeArea()
                .background(Color(red: 0.106, green: 0.114, blue: 0.122))
                .statusBarHidden(true)
                .persistentSystemOverlays(.hidden)
                .onAppear {
                    UIApplication.shared.isIdleTimerDisabled = true
                    game.startIfNeeded()
                }
                .onChange(of: scenePhase) { phase in
                    if phase == .active { game.startIfNeeded() }
                }
        }
    }
}

/// 管理內建伺服器與 WebView。App 回到前景時，如果系統已經把伺服器停掉，就重新啟動並重新載入頁面。
final class GameHost: ObservableObject {
    let webView: WKWebView
    private var server: GameServer?
    private var starting = false

    init() {
        let config = WKWebViewConfiguration()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        let web = WKWebView(frame: .zero, configuration: config)
        web.isOpaque = false
        web.backgroundColor = UIColor(red: 0.106, green: 0.114, blue: 0.122, alpha: 1)
        web.scrollView.isScrollEnabled = false
        web.scrollView.bounces = false
        web.scrollView.alwaysBounceVertical = false
        web.scrollView.alwaysBounceHorizontal = false
        web.scrollView.bouncesZoom = false
        web.scrollView.minimumZoomScale = 1
        web.scrollView.maximumZoomScale = 1
        web.scrollView.pinchGestureRecognizer?.isEnabled = false
        web.scrollView.showsVerticalScrollIndicator = false
        web.scrollView.showsHorizontalScrollIndicator = false
        web.allowsBackForwardNavigationGestures = false
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.allowsLinkPreview = false
        webView = web
    }

    /// 除錯版可以用啟動參數 `-shot fight`、`-shot lobby` 直接進到指定畫面，給模擬器拍商店截圖用
    static var shotQuery: String {
        #if DEBUG
        if let name = UserDefaults.standard.string(forKey: "shot"), name.allSatisfy({ $0.isLetter }) {
            return "?shot=\(name)&frames=\(UserDefaults.standard.integer(forKey: "shotFrames"))"
        }
        #endif
        return ""
    }

    func startIfNeeded() {
        if starting { return }
        if let s = server, s.isRunning { return }
        starting = true
        server?.stop()
        let root = Bundle.main.resourceURL?.appendingPathComponent("web", isDirectory: true)
        let s = GameServer { path in
            guard let root = root else { return nil }
            return try? Data(contentsOf: root.appendingPathComponent(path))
        }
        server = s
        s.start(preferred: 8080) { [weak self] port in
            guard let self = self else { return }
            self.starting = false
            if let port = port, let url = URL(string: "http://127.0.0.1:\(port)/\(GameHost.shotQuery)") {
                self.webView.load(URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData))
            } else {
                self.webView.loadHTMLString("<h3 style='color:#fff;font-family:sans-serif;padding:40px'>無法啟動內建伺服器</h3>", baseURL: nil)
            }
        }
    }
}

struct GameWebView: UIViewRepresentable {
    let host: GameHost
    func makeUIView(context: Context) -> WKWebView { host.webView }
    func updateUIView(_ uiView: WKWebView, context: Context) { }
}

#if DEBUG
/// 拍商店截圖用：啟動參數 `-shotLandscape YES` 會把畫面固定成橫向（模擬器沒辦法用指令旋轉）
final class ShotDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
        UserDefaults.standard.bool(forKey: "shotLandscape") ? .landscapeRight : .allButUpsideDown
    }
}
#endif
