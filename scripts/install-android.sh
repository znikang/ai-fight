#!/usr/bin/env bash
# 部位損傷 RPG — 下載最新 APK 並安裝到 Android 手機（macOS / Linux）
#
# 用法：
#   ./install-android.sh                 下載最新版並安裝到所有已連線的手機
#   ./install-android.sh --pair 192.168.0.126:41234 123456   第一次用無線偵錯：先配對（配對碼畫面的 IP:埠 和 6 位數配對碼）
#   ./install-android.sh --wifi 192.168.0.126:37851   用無線偵錯連線再安裝（無線偵錯主畫面的 IP:埠，不是 5555）
#   ./install-android.sh --apk ~/Downloads/AiFight.apk   安裝本機的 APK
#   ./install-android.sh --build         從原始碼 build（需要 JDK 17）再安裝
#   ./install-android.sh --no-launch     安裝後不自動開啟
#
# 手機需先開「開發人員選項 → USB 偵錯」，第一次連線要在手機上按「允許」。

set -euo pipefail

REPO="znikang/ai-fight"
APK_URL="https://github.com/$REPO/releases/download/latest/AiFight.apk"
PKG="com.znikang.aifight"
ACTIVITY="$PKG/.MainActivity"

APK=""
WIFI=""
PAIR=""
PAIR_CODE=""
BUILD=0
LAUNCH=1

red()   { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
gold()  { printf '\033[33m%s\033[0m\n' "$*"; }
die()   { red "✗ $*"; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apk) APK="${2:-}"; shift 2 ;;
    --wifi) WIFI="${2:-}"; shift 2 ;;
    --pair) PAIR="${2:-}"; PAIR_CODE="${3:-}"; shift 2; [[ -n "$PAIR_CODE" ]] && shift ;;
    --build) BUILD=1; shift ;;
    --no-launch) LAUNCH=0; shift ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "不認得的參數：$1（用 --help 看用法）" ;;
  esac
done

# ---- 1. 找 adb ----
find_adb() {
  if command -v adb >/dev/null 2>&1; then command -v adb; return; fi
  for p in "$HOME/Library/Android/sdk/platform-tools/adb" \
           "${ANDROID_HOME:-/nonexistent}/platform-tools/adb" \
           "${ANDROID_SDK_ROOT:-/nonexistent}/platform-tools/adb" \
           "/opt/homebrew/bin/adb" "/usr/local/bin/adb"; do
    [[ -x "$p" ]] && { echo "$p"; return; }
  done
  return 1
}

ADB="$(find_adb || true)"
if [[ -z "$ADB" ]]; then
  gold "找不到 adb（Android 的安裝工具）。"
  if command -v brew >/dev/null 2>&1; then
    read -r -p "要用 Homebrew 安裝 android-platform-tools 嗎？[Y/n] " ans
    if [[ ! "$ans" =~ ^[Nn] ]]; then
      brew install --cask android-platform-tools
      ADB="$(find_adb || true)"
    fi
  fi
  [[ -n "$ADB" ]] || die "請先安裝 adb：brew install --cask android-platform-tools"
fi
green "✓ adb：$ADB"

# ---- 2. 準備 APK ----
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if [[ "$BUILD" == 1 ]]; then
  ROOT="$(cd "$(dirname "$0")/.." && pwd)"
  [[ -f "$ROOT/android/gradlew" ]] || die "找不到 gradlew，--build 要在專案資料夾裡執行"
  gold "→ 從原始碼 build…"
  (cd "$ROOT/android" && ./gradlew assembleDebug -q)
  APK="$ROOT/android/app/build/outputs/apk/debug/app-debug.apk"
elif [[ -z "$APK" ]]; then
  APK="$WORK/AiFight.apk"
  gold "→ 下載最新版 APK…"
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh release download latest -R "$REPO" -p 'AiFight.apk' -O "$APK" --clobber
  else
    curl -fL --progress-bar -o "$APK" "$APK_URL" || die "下載失敗：$APK_URL"
  fi
fi

[[ -f "$APK" ]] || die "找不到 APK：$APK"
# APK 是 zip 格式，開頭是 "PK"
[[ "$(head -c 2 "$APK")" == "PK" ]] || die "下載到的不是 APK（可能是權限或網路問題）：$APK"
green "✓ APK：$(basename "$APK")（$(du -h "$APK" | cut -f1 | tr -d ' ')）"

# ---- 3. 連線手機 ----
"$ADB" start-server >/dev/null 2>&1 || true
if [[ -n "$PAIR" ]]; then
  gold "→ 配對 ${PAIR}…"
  if [[ -z "$PAIR_CODE" ]]; then read -r -p "  輸入手機上顯示的 6 位數配對碼：" PAIR_CODE; fi
  out="$("$ADB" pair "$PAIR" "$PAIR_CODE" 2>&1 || true)"; echo "$out" | sed 's/^/   /'
  grep -qi "Successfully paired" <<<"$out" || die "配對失敗：確認手機還停在「使用配對碼配對裝置」畫面，IP:埠和配對碼都要用那個畫面上的。"
  green "✓ 配對完成"
  if [[ -z "$WIFI" ]]; then
    gold "  接著用無線偵錯主畫面「IP 位址和通訊埠」那組（跟配對的埠不同）："
    read -r -p "  輸入 IP:埠：" WIFI
  fi
fi
if [[ -n "$WIFI" ]]; then
  gold "→ Wi-Fi 連線 ${WIFI}…"
  out="$("$ADB" connect "$WIFI" 2>&1 || true)"; echo "$out" | sed 's/^/   /'
  if ! grep -qE "connected to|already connected" <<<"$out"; then
    red "✗ 連不上 ${WIFI}。Android 11 以後的無線偵錯："
    echo "   1. 手機和 Mac 要在同一個 Wi-Fi"
    echo "   2. 開發人員選項 → 無線偵錯 → 開啟；主畫面會顯示「IP 位址和通訊埠」，埠號每次開啟都會變（不是 5555）"
    echo "   3. 第一次要先配對：點「使用配對碼配對裝置」，然後"
    echo "      ./scripts/install-android.sh --pair 配對畫面的IP:埠 配對碼 --wifi 主畫面的IP:埠"
    exit 1
  fi
fi

devices() { "$ADB" devices | awk 'NR>1 && $2=="device" {print $1}'; }
DEVS=()
while IFS= read -r d; do [[ -n "$d" ]] && DEVS+=("$d"); done < <(devices)

if [[ ${#DEVS[@]} -eq 0 ]]; then
  if "$ADB" devices | awk 'NR>1' | grep -q unauthorized; then
    die "手機還沒授權：請解鎖手機，在「允許 USB 偵錯？」按允許，然後再跑一次。"
  fi
  red "✗ 沒有偵測到手機。請確認："
  echo "   1. 手機用 USB 接上 Mac（要能傳資料的線）"
  echo "   2. 設定 → 關於手機 → 連點「版本號碼」7 次，開啟開發人員選項"
  echo "   3. 設定 → 開發人員選項 → 開啟「USB 偵錯」"
  echo "   或用 Wi-Fi：開發人員選項 → 無線偵錯，然後 ./install-android.sh --wifi IP:PORT"
  exit 1
fi

# ---- 4. 安裝 ----
FAIL=0
for d in "${DEVS[@]}"; do
  name="$("$ADB" -s "$d" shell getprop ro.product.model 2>/dev/null | tr -d '\r')"
  gold "→ 安裝到 ${name:-$d}（${d}）…"
  out="$("$ADB" -s "$d" install -r "$APK" 2>&1)" || true
  if grep -q "Success" <<<"$out"; then
    green "✓ 安裝完成"
  elif grep -qE "INSTALL_FAILED_UPDATE_INCOMPATIBLE|signatures do not match" <<<"$out"; then
    gold "  手機上的舊版簽章不同，必須先移除舊版才能安裝（遊戲裡的名字設定會清掉）。"
    read -r -p "  要移除舊版再安裝嗎？[y/N] " ans
    if [[ "$ans" =~ ^[Yy] ]]; then
      "$ADB" -s "$d" uninstall "$PKG" >/dev/null
      if "$ADB" -s "$d" install "$APK" | grep -q Success; then green "✓ 安裝完成"; else red "✗ 安裝失敗"; FAIL=1; continue; fi
    else
      red "✗ 略過這支手機"; FAIL=1; continue
    fi
  else
    red "✗ 安裝失敗："; echo "$out" | sed 's/^/   /'; FAIL=1; continue
  fi
  if [[ "$LAUNCH" == 1 ]]; then
    "$ADB" -s "$d" shell am start -n "$ACTIVITY" >/dev/null 2>&1 && green "✓ 已開啟 部位損傷 RPG"
  fi
done

exit $FAIL
