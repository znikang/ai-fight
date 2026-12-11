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
                .fullScreenCover(isPresented: $game.scanning) {
                    ScanSheet { code in game.scanning = false; game.scanned(code) }
                }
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
final class GameHost: NSObject, ObservableObject, WKScriptMessageHandler {
    /// 網頁按「掃 QR code 加入對戰」時打開掃描畫面
    @Published var scanning = false
    let webView: WKWebView
    private var server: GameServer?
    private var starting = false

    override init() {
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
        super.init()
        web.configuration.userContentController.add(WeakHandler(self), name: "aifight")
    }

    /// 除錯版可以用啟動參數 `-shot fight`、`-shot lobby` 直接進到指定畫面，給模擬器拍商店截圖用
    static var shotQuery: String {
        #if DEBUG
        if let name = UserDefaults.standard.string(forKey: "shot"), name.allSatisfy({ $0.isLetter }) {
            let host = (UserDefaults.standard.string(forKey: "shotHost") ?? "").filter { $0.isNumber || $0 == "." || $0 == ":" }
            return "?shot=\(name)&frames=\(UserDefaults.standard.integer(forKey: "shotFrames"))&host=\(host)"
        }
        #endif
        return ""
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.body as? String == "scan" { scanning = true }
    }

    /// 把掃到的文字交給網頁；是不是合法的房間網址由網頁判斷
    func scanned(_ text: String) {
        guard let data = try? JSONEncoder().encode(text), let js = String(data: data, encoding: .utf8) else { return }
        webView.evaluateJavaScript("window.onQrScanned && window.onQrScanned(\(js), null)", completionHandler: nil)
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

/// WKUserContentController 會強參考 handler；用這個轉一手避免循環參考
final class WeakHandler: NSObject, WKScriptMessageHandler {
    weak var target: WKScriptMessageHandler?
    init(_ target: WKScriptMessageHandler) { self.target = target }
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) { target?.userContentController(c, didReceive: m) }
}
