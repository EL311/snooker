# Snooker · 司諾克

![3D 球桌](Browser.png)

3D 球桌按「袋口」可切換六個近看角度。球會擦碰袋角、落入網袋，再沿斜架滾向擋桿。網袋為固定網面，PhysX 使用固定碰撞面、集球架和球體剛體模擬落袋，繩網不會變形。

![紅球停在集球架](Collector.png)


主機需要 Linux、Python 3.10 以上及獨立 Omniverse Kit。執行以下指令後用瀏覽器開啟 [本機球桌](http://127.0.0.1:8766/)。使用者自行啟停，預設使用 8766，與九球的 8765 分開。

```bash
cd ~/snooker
./play.sh
```

`./play.sh` 會自動啟動獨立 Omniverse Kit Headless，無須 Isaac Sim。已測試 Kit 110.4.1。預設使用 `~/kit-app-template/_build/linux-x86_64/release`，其他安裝位置請設定 `OMNI_KIT_ROOT` 指向含 `kit/kit` 和 `extscache/omni.physx-*` 的 release 目錄。Kit 不隨 ZIP 分發。找不到引擎會停止啟動。主機印出 `PhysX ready`、場景與球數後即可使用，Ctrl+C 一併停止網頁和 Kit。

主機在 USD session layer 設定球位及線性阻尼 0.16，從擊球點、桿速換算初速和角速度。球桿抬角只做視覺避讓。CPU PhysX 每秒執行 240 步，每秒取樣 30 次位置及旋轉，最多預演 18 秒。物理事件交給 Python 判例，出桿沿用最新相同參數的預演，雙方瀏覽器播放同一份軌跡。調整瞄準需等主機重新試算。可用 `python3 tools/test_pockets.py` 驗證六袋及集球。

預設同機雙人。點「邀請對手」將一次性連結傳給同一區網的朋友。朋友不必安裝任何程式。網路使用 HTTP，請只在信任的區網使用。重新整理可沿用座位。「連線管理」可更換對手或關閉區網。Ctrl+C 停止服務並結束本場。可選用 `--lan`、`--port`、`--address` 和 `--no-browser`。

## 操作

- 3D 點桌面瞄準，拖曳旋轉，右鍵平移，滾輪縮放，雙擊設定旋轉中心。WASD 移動、Q/E 升降。觸控支援單指旋轉及雙指平移縮放。兩端鏡頭獨立，可切換桿後及俯視。
- 青線跟隨白球，金線跟隨首碰子球。可調整力道及擊球點，方向鍵微調 0.1°、Shift 加方向鍵微調 0.5°。空白鍵出桿。
- 開球、白球落袋後及重置黑球時，母球在手。按「擺放母球」點 D 區，俯視也可拖曳白球。按「母球復位至 D 區」回到本桿初始位置。
- 犯規後可以接受現位或請對手從現位再打。若未先碰合法球、介面提供 Miss 選項，請雙方依裁判判斷確認後再按「判 Miss · 復位重打」。會回復整桌及擊球順序，保留已判罰分。可直接擊中且連續兩次復位失敗會發出警告。
- 紅球每顆 1 分，進紅後以選單指定彩球。最後一紅後還能打一次任選彩球，再依黃、綠、棕、藍、粉、黑清台。每一桿只取最高罰分，4 至 7 分加給對手。犯規後若形成障礙可選擇指定自由球替代目標。最後黑球後同分會重置黑球並抽籤選先後。總局數與單局分數分開計，下一局輪流開球。

## 規則與模擬範圍

依 [WST 規則入口](https://www.wst.tv/wpbsa/rules-of-snooker/) 和 [WPBSA 官方規則第 1 至 3 節](https://www.wpbsa.com/wp-content/uploads/2198_WPBSA-Rulebook-2024-25.pdf) 建立桌面判例。球桌內徑 3569 × 1778 mm、球徑 52.5 mm、D 半徑 292 mm、開球線距底庫 737 mm。袋口幾何、球重、阻尼和摩擦為模擬近似。球桌與球桿網格取自 Snooker.usd，網頁使用 [Three.js](web/vendor/THREE-LICENSE.txt) 和主機端 PhysX 剛體模擬，坐標等比換算。球桿抬高是視覺避讓，不計跳球、弧線或離桌。

自由球遮擋採用兩側切線和 D 區取樣，近乎同時碰撞、貼球及極小縫隙可能誤判。Miss 是否盡力由玩家確認，程式簡化需要罰分時的例外。沒有真人裁判對行為、服裝碰球、違反運動精神、僵局等的判決。對局資料僅保留在主機記憶體。

## 開發

`python3 tools/test_rules.py` 執行規則測試。Snooker.usd 是可獨立開啟的物理場景，Break.usda 是開球層，互動控制、網路與裁判功能在網頁版。重建會覆寫場景與網頁模型。

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python tools/build.py
.venv/bin/python tools/export_web.py
```
