# iOS 上架準備

專案這邊已經備妥的部分，和需要你用 Apple 帳號親手做的部分。

## 已經備妥

| 項目 | 狀態 |
| --- | --- |
| Bundle ID | `com.znikang.aifight`（想改要在送出第一版之前改） |
| 版本 | 1.0（build 1）；每次重新上傳要把 build 加 1 |
| 最低系統 | iOS 16，iPhone 與 iPad |
| App 圖示 | 1024×1024，無透明 |
| 權限說明 | `Info.plist` 的 `NSLocalNetworkUsageDescription`（開房、加入）與 `NSCameraUsageDescription`（掃 QR code） |
| 出口合規 | `ITSAppUsesNonExemptEncryption = false`，上傳時不會再被問 |
| 隱私權清單 | `AiFight/PrivacyInfo.xcprivacy`：不追蹤、不蒐集資料 |
| 隱私權政策網址 | https://znikang.github.io/ai-fight/privacy.html |
| 支援網址 | https://znikang.github.io/ai-fight/ |
| 素材授權標示 | 主選單下方（Sintel、Jay 是 CC-BY，必須保留） |
| 截圖 | `AppStore/screenshots/`：iPhone 6.9 吋（2868×1320）與 6.3 吋（2622×1206）各 5 張，在 iPhone 17 Pro Max / 17 Pro 模擬器拍的；iPad 13 吋（2752×2064）2 張是電腦繪圖的草稿 |
| 編譯檢查 | GitHub Actions 每次推送都會做一次實機 Release 編譯（不簽章） |

iPhone 截圖由 GitHub Actions 的「iOS screenshots」workflow 在模擬器上產生（手動啟動，結果存到 `shots-pro`、`shots-max` 分支，畫面是直放的，要逆時針轉 90 度）。App Store Connect 只強制要求 6.9 吋那一組。iPad 那兩張仍是草稿，建議換成實機或模擬器截圖。

## 需要你做的

1. **加入 Apple Developer Program**（每年 US$99）。沒有付費帳號不能上傳。
2. **簽章**：用 Xcode 打開 `ios/AiFight.xcodeproj`，在 Signing & Capabilities 選你的 Team，保持 Automatically manage signing。
3. **實機測試**：接上 iPhone 執行一次。目前只在模擬器編譯過，沒有在實機上跑過，請至少確認：
   - 遊戲能載入、觸控操作正常、有聲音
   - 按「開房對戰」會跳出區域網路權限；另一支手機用 App 的「掃 QR code 加入對戰」（會問相機權限）能加入並打完一場
   - App 退到背景再回來能繼續
4. **建立 App 記錄**：到 App Store Connect 新增 App，Bundle ID 選 `com.znikang.aifight`，主要語言選繁體中文。
5. **上傳**：Xcode 選 Any iOS Device，Product > Archive，完成後 Distribute App > App Store Connect。
6. **先用 TestFlight** 裝到自己的手機確認，再送審。
7. **填寫商店資料**（下面有草稿），送出審查。

## 商店資料草稿

- **名稱**：i肉搏戰
- **副標題**：沒有血條的中世紀對決
- **類別**：遊戲 > 動作；次要：角色扮演
- **價格**：免費
- **關鍵字**：決鬥,劍術,格鬥,中世紀,對戰,區網,部位破壞,格擋,騎士,動作,雙人,連線
- **宣傳文字**：打傷他的手，他就握不住劍；打傷他的腿，他就站不穩。沒有血條，只有要害。

**描述**

這是一款沒有血條的 3D 決鬥遊戲。

敵人不會因為被砍很多刀就倒下。你要瞄準部位：打傷慣用手讓他揮不動武器，打傷腿讓他跑不掉，等他露出破綻，再對要害補上致命一擊。你自己也適用同一套規則。

・六個可瞄準的部位，每個部位有輕傷、重傷、殘廢三個階段
・體力會隨著打鬥下降，亂揮只會讓自己喘不過氣
・格擋、瞬間格擋、閃避、踢擊、盾擊與多段連招
・敵人出招前有預兆，看得懂才擋得住
・十個可選角色，兩種美術風格
・同一個 Wi-Fi 上最多 4 人大亂鬥：一人開房，其他人在 App 裡掃 QR code 就能加入，人不夠可以加電腦；沒裝 App 的朋友也能用瀏覽器加入
・不需要網際網路，沒有廣告，不蒐集任何資料

## App Store Connect 問卷

- **App 隱私權**：選「不蒐集資料」。
- **年齡分級**：遊戲有寫實的武器打鬥與斷肢，「寫實暴力」請照實選頻繁／強烈，預期會落在 16+ 以上。填輕了被退件的機會很高。
- **版權**：填你的名字與年份。
- **審查備註**（建議貼上）：

  > 單人練習不需要任何設定即可遊玩。「開房對戰」是區域網路多人對戰（最多 4 人，可用電腦補位）：App 在本機開啟一個只在同一個 Wi-Fi 內可連線的房間，其他裝置用 App 內的「掃 QR code 加入對戰」（或瀏覽器）加入，這是需要區域網路與相機權限的原因。App 不連線到任何外部伺服器，也不蒐集資料。遊戲內容全部內建在 App 裡，不會下載或執行外部程式碼。

## 可能被審查問到的地方

- **4.2 最低功能**：遊戲畫面是內建的 WebView。內容完全內建、可離線遊玩，一般不成問題，但若被問到，用上面的審查備註說明。
- **區域網路權限**：使用者拒絕時只影響開房，單人練習照常可玩。
- **角色素材**：Sintel、Jay 是 Blender Studio 的 CC-BY 素材，可商用但必須標示；其他是 CC0。
