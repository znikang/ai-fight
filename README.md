# ai-fight：i肉搏戰

沒有血條的 3D 動作對戰遊戲。攻擊只會累積各部位的損傷，要趁對手露出破綻時命中要害，或對瀕死的對手處決，才能擊殺。支援單人練習（一次對付 1 到 3 個電腦）與區網多人大亂鬥（最多 4 人，可用電腦補位，被淘汰後觀戰到這場結束），電腦與手機瀏覽器都能玩。

## 馬上試玩（區網對戰）

需要 Node.js 18 以上，不用安裝任何套件：

```bash
git clone https://github.com/znikang/ai-fight
cd ai-fight
node server/server.mjs
```

終端機會印出網址。兩台裝置連同一個 Wi-Fi：

1. 第一台打開網址，按「開房對戰」，畫面會出現 QR code。
2. 第二台用手機相機掃 QR code（或輸入畫面上的網址）就會加入並開始。

只想自己玩就按「單人練習」。

## Android App

每次推送到 `main`，GitHub Actions 會建置 APK 並發布到 [latest release](https://github.com/znikang/ai-fight/releases/tag/latest)。

```bash
./scripts/install-android.sh            # 下載最新版，裝到 USB 連線的手機並開啟
./scripts/install-android.sh --help     # 無線偵錯、安裝本機 APK 等其他用法
```

App 內建和 `server/server.mjs` 相同的區網伺服器：在 App 裡按「開房對戰」，對手在自己的 App 主選單按「掃 QR code 加入對戰」掃房主畫面上的 QR code，就會直接在 App 裡加入。沒裝 App 的人也可以用手機相機掃同一個 QR code，在瀏覽器裡玩。

沒有 Wi-Fi 時，在開房畫面按「沒有 Wi-Fi？開手機熱點」。App 會開一個只給這場對戰用的熱點（沒有網際網路），畫面出現兩個 QR code：對手先掃第一個連上熱點，再掃第二個加入對戰。第一次使用會詢問權限：Android 13 以上是「鄰近裝置」，較舊的版本是「定位」，而且要打開手機的定位功能。如果手機原本就開著「個人熱點」，要先關掉。

## iOS App

用 Xcode 打開 `ios/AiFight.xcodeproj`，在 Signing & Capabilities 選你的 Team，接上 iPhone 按 Run。第一次開房時 iOS 會詢問「區域網路」權限，要按允許，其他手機才連得進來。

iOS App 和 Android App 一樣內建區網伺服器，iPhone 也能開房；對手一樣用瀏覽器掃 QR code 加入。注意 iOS 把 App 切到背景後會暫停伺服器，開房期間要讓 App 留在前景。

## 玩法

- 六個部位（頭、軀幹、慣用手、非慣用手、左腿、右腿）各有完好、輕傷、重傷、殘廢四級。
- 損傷不會致死。對手力竭、被破防、被彈反、倒地時是「破綻」，這時打頭或軀幹會一擊致命；對手瀕死時可以靠近處決。
- 所有動作都消耗體力，連續出招越打越累，體力歸零會力竭。
- 招式：三段連擊、迴旋斬、衝刺突刺、閃身斬、盾擊、踢擊、彈反。遊戲內「招式」表有按法。

操作說明在遊戲畫面右下角（手機按上方的「招式」）。

## 專案結構

| 路徑 | 內容 |
| --- | --- |
| `web/` | 遊戲本體（Three.js）。`index.html` 是全部的遊戲程式，數值集中在開頭的 `CFG` |
| `web/models.js` | 可愛風格的角色模型與動畫，以 base64 內嵌 |
| `web/assets/real/` | 寫實風格的角色、動畫、劍與盾（`.glb`） |
| `web/vendor/` | Three.js、QR code 產生器，隨專案附上，沒有網際網路也能玩 |
| `server/server.mjs` | 區網伺服器：提供網頁，並在房主與挑戰者之間轉送訊息 |
| `android/` | Android App：全螢幕 WebView 加上內建伺服器（`GameServer.java`） |
| `scripts/install-android.sh` | 下載最新 APK 並安裝到手機 |
| `ios/` | iOS App：全螢幕 WKWebView 加上內建伺服器（`GameServer.swift`） |

## 連線方式

- 一位房主加上最多三位挑戰者。房主在開房畫面看得到誰加入了，可以加電腦補位，按「開始對戰」才開打。
- 房主的裝置負責計算整場戰鬥，每秒 30 次把所有角色的狀態和特效事件送給每一位挑戰者。
- 挑戰者只送出操作（移動、格擋、出招、選了誰當目標），畫面依房主送來的狀態顯示。
- 出招只會打到自己鎖定的目標；多人時用「換目標」（鍵盤 T）或點上方的名牌切換。
- 對戰中才連上的人要等下一場；對戰中離線的人，角色交給電腦接手。
- 伺服器不懂遊戲規則，只轉送訊息：房主的訊息轉給每一位挑戰者，挑戰者的訊息前面加上他的編號再轉給房主。Android 與 iOS App 內建的伺服器做一樣的事，三個版本都用 `ios/Tests/smoke.mjs` 檢查行為一致。
- 房主和挑戰者的版本要一致（在 App 裡掃碼加入時，挑戰者跑的是自己那份遊戲）。

## 角色風格

主選單可以切換「角色風格」，並用 ◀ ▶ 選自己的角色和單人練習的對手，畫面會即時預覽；選擇會記在裝置上。對戰時雙方各用自己選的角色，風格跟著房主。

- **寫實**（預設）：十個角色可選，包含 Sintel 女劍士、Jay、男女木人、狼面殺手、警察、醫生、防護衣、怪物、殭屍，各拿不同的武器和盾。模型原本是一整塊，載入時依骨架切成六個部位。
- **可愛**：KayKit 的騎士與蠻族，模型本身就分成六個部位。

要加新角色，把綁在同一套骨架上的 `.glb` 放進 `web/assets/real/`，在 `web/index.html` 的 `STYLE_DEFS.real.chars` 加一行（名稱、檔名、武器、盾）即可；動畫對應表也在同一處。


「繪本」風格有兩個原創角色「小旅人」和「阿烈」（用 Blender 腳本建模，來源在 `tools/blender/`），也可以選寫實風格的角色；畫面改成卡通著色加描邊，場景換成暖色的天空與柔和的光。主選單的「角色風格」按鈕依序切換寫實、繪本、可愛。
## iOS 上架

上架前的檢查清單、商店資料草稿與截圖在 [ios/AppStore.md](ios/AppStore.md)。隱私權政策與支援頁在 `docs/`，由 GitHub Pages 發布。

## 素材與授權

- Sintel、Jay：© Blender Studio，[CC-BY](https://creativecommons.org/licenses/by/4.0/)。取自 [Mesh2Motion](https://github.com/scottpetrovic/mesh2motion-app) 重新綁定骨架的版本。
- 其他寫實角色、動畫、武器與盾：[Mesh2Motion](https://github.com/scottpetrovic/mesh2motion-app)，CC0。木人作者 Quaternius，警察、醫生、殺手、防護衣、怪物作者 elbolilloduro，殭屍作者 Kenney；部分人形動畫來自 Quaternius。
- 可愛角色與動畫：[KayKit Adventurers](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0)，Kay Lousberg，CC0。
- [Three.js](https://threejs.org/)（含 meshopt 解碼器），MIT。
- [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator)，MIT。
