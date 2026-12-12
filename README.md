# 靜宜預排課

115-1 Python 期末專題。用爬蟲即時抓靜宜大學的課程與修課人數，在網頁上排出一週課表，衝堂直接標出來，排好的課表可以存檔。

**線上展示（不用安裝）：<https://kurihararyder.github.io/1151-py-final-project/>**，說明見 [GitHub Pages 展示版](#github-pages-展示版)。

資料來源：

- 課程：[靜宜大學課綱查詢系統](https://mypu.pu.edu.tw/Framework/Academic/CourseCatalogSys/)
- 即時人數：[即時修課人數查詢](https://alcat.pu.edu.tw/choice/q_person.php)

![左邊查課，右邊課表；滑鼠停在 2246 上，課表用紅色虛線框提醒它會和 2245 衝堂](docs/screenshot.png)

![查詢條件，欄位和課綱查詢系統相同](docs/filters.png)

## 功能

- **查詢條件和課綱系統一樣**：學期別、選課代號、星期、節次、大樓、修別、課程名稱、授課教師、開課單位、開課班級（選了開課單位才會出現）、課程種類、語言。也可以只打課程或老師名稱快速查。
- **滑過就預覽**：滑鼠移到查詢結果的某一列，右邊課表會用虛線框出那門課的位置；會衝堂的話，框會變成紅色並寫出跟哪門課衝。
- **一週課表**：必修紅、選修藍、通識綠。同一天連續的節次合成一塊，衝堂的課並排顯示，上方統計課程數、學分、衝堂節數。
- **節次時間**：課表左邊每一節都標上開始時間，滑到課程方塊上會顯示完整上課時段；查詢條件的「節次」選單也附上時間。對照表在 `pu_course/timeslot.py` 的 `PERIOD_TIMES`，第 2～10 節是用選課系統匯出的課表核對過的，第 1 節、中午、第 11～13 節還沒確認，暫時只顯示節次。
- **用選課代號快速加入**：右邊課表上方輸入選課代號（例如 `0793 1681`），一次可以加好幾門，用空白或逗號隔開；找不到的代號會列出來，加錯了可以按「復原」。
- **即時人數**：查詢結果捲到哪就查到哪（不會一次對學校送幾百個查詢），加入課表時也會自動查，按「更新即時人數」可以全部重抓。顯示方式跟著選課階段走：
  - 初選（一階）：顯示「登記人數/上限」，例如 `47/50`；通識顯示志願登記人數，滑過去看第 1～10 志願各幾人。登記超過上限會變紅，但初選要依優先權排序，登記不代表選上。上限是 0 的課顯示「上限未定」。
  - 加退選：顯示餘額和「已選/上限」，額滿變紅。
  - 修課人數查詢只查得到目前這個學期（網頁上方會寫，例如「115下學期第一階段」），查別的學期時名額欄顯示「無資料」，因為選課代號每學期重新編號，同一個代號在別學期是別門課。
- **篩選**：勾「不顯示會衝堂的課」或「只看還有名額」。
- **存檔**：方案存成 `data/plans/方案名稱.json`，之後可以載入；也能匯出 CSV（Excel 開得了）或直接列印課表。目前的課表會自動記在瀏覽器裡，重新整理不會不見。
- **網址記住查詢條件**：查詢後網址會帶上條件，複製網址給同學就能看到同樣的結果。

## 安裝（WSL）

我們的示範環境是 Windows 上的 **WSL（Ubuntu）**。下面每一步都寫了要在哪裡輸入：

- **PowerShell**：Windows 開始功能表搜尋「PowerShell」。
- **Ubuntu 終端機**：開始功能表搜尋「Ubuntu」，或在 PowerShell 輸入 `wsl`。提示字元長得像 `使用者名稱@電腦名稱:~$`。

除了第 1 步，其他指令都在 **Ubuntu 終端機**裡輸入。

> 不想裝 WSL？直接跳到 [Windows（不裝 WSL）](#windows不裝-wsl)，全部在 PowerShell 裡完成。

### 1. 安裝 WSL（已經裝過就跳過）

在 **PowerShell（以系統管理員身分執行）** 輸入：

```powershell
wsl --install
```

裝完重新開機，Ubuntu 會自己打開，要你設定 Linux 的使用者名稱和密碼（輸入密碼時畫面不會顯示字，這是正常的）。這組密碼之後 `sudo` 會用到。

確認版本是 WSL 2（在 PowerShell 輸入）：

```powershell
wsl -l -v
```

`VERSION` 那一欄要是 `2`。

### 2. 安裝 Python 和 Git

在 **Ubuntu 終端機** 輸入：

```bash
sudo apt update
```

```bash
sudo apt install -y python3 python3-venv python3-pip git
```

確認版本（Python 要 3.10 以上，Ubuntu 22.04 和 24.04 內建的都可以）：

```bash
python3 --version
```

```bash
git --version
```

### 3. 下載專案

先回到 Linux 的家目錄再下載。不要放在 `/mnt/c/...`（也就是 Windows 的 C 槽），從 WSL 讀寫那裡的檔案會慢很多。

```bash
cd ~
```

```bash
git clone https://github.com/Kurihararyder/1151-py-final-project.git
```

```bash
cd ~/1151-py-final-project
```

想用 Windows 的檔案總管看專案資料夾，在這個資料夾裡輸入 `explorer.exe .`（最後有一個點）。

### 4. 建立虛擬環境並安裝套件

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

啟用成功後，提示字元最前面會多出 `(.venv)`。接著安裝套件：

```bash
pip install -r requirements.txt
```

會裝 Flask、requests、BeautifulSoup、lxml 和 pytest。

### 5. 啟動

```bash
python app.py
```

看到 `Running on http://127.0.0.1:5000` 後，用 **Windows 的瀏覽器**（Chrome、Edge 都可以）打開 <http://localhost:5000>。

要關掉伺服器，回到 Ubuntu 終端機按 `Ctrl + C`。

### 之後每次示範

每次打開新的 Ubuntu 終端機，都要先進到資料夾、啟用虛擬環境，再啟動：

```bash
cd ~/1151-py-final-project
```

```bash
source .venv/bin/activate
```

```bash
python app.py
```

## 更新

專案有新版本時，在 **Ubuntu 終端機** 依序輸入。伺服器如果還開著，先按 `Ctrl + C` 關掉。

```bash
cd ~/1151-py-final-project
```

```bash
git pull
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt --upgrade
```

```bash
python app.py
```

回到 Windows 瀏覽器按 `Ctrl + Shift + R` 強制重新整理，才會載入新的樣式和程式。

存好的方案在 `data/plans/`，`git pull` 不會動到它們。

如果 `git pull` 說本機有修改、無法合併，可以先把你的修改暫存起來再更新（之後用 `git stash pop` 拿回來）：

```bash
git stash
```

```bash
git pull
```

## Windows（不裝 WSL）

不想裝 WSL 的話，也可以直接在 Windows 上跑。下面的指令**全部在 PowerShell 裡輸入**（開始功能表搜尋「PowerShell」，一般權限就可以，不用系統管理員）。

### 1. 安裝 Python 和 Git（已經裝過就跳過）

先檢查有沒有裝過，兩個都印出版本號就直接跳到第 2 步：

```powershell
py --version
```

```powershell
git --version
```

沒有的話用 winget 安裝（Windows 10/11 內建）：

```powershell
winget install -e --id Python.Python.3.12
```

```powershell
winget install -e --id Git.Git
```

也可以到 <https://www.python.org/downloads/> 下載安裝檔，安裝第一個畫面記得勾 **Add python.exe to PATH**；Git 到 <https://git-scm.com/download/win> 下載，一路按「Next」即可。

**裝完要把 PowerShell 關掉再重開**，新的指令才找得到。

### 2. 下載專案

```powershell
cd $HOME
```

```powershell
git clone https://github.com/Kurihararyder/1151-py-final-project.git
```

```powershell
cd $HOME\1151-py-final-project
```

專案會放在 `C:\Users\你的使用者名稱\1151-py-final-project`。

### 3. 建立虛擬環境並安裝套件

```powershell
py -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

啟用成功的話，提示字元最前面會出現 `(.venv)`。如果出現紅字「**因為這個系統上已停用指令碼執行**」，先執行下面這行（只要做一次），再重新啟用：

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

```powershell
pip install -r requirements.txt
```

> 用「命令提示字元（cmd）」而不是 PowerShell 的話，啟用指令改成 `.venv\Scripts\activate.bat`。

### 4. 啟動

```powershell
python app.py
```

看到 `Running on http://127.0.0.1:5000` 就成功了，用瀏覽器打開 <http://localhost:5000>。要停止伺服器就在 PowerShell 按 `Ctrl + C`。

5000 埠被占用的話換一個埠（瀏覽器改開 <http://localhost:5001>）：

```powershell
$env:PORT=5001; python app.py
```

### 之後每次示範

```powershell
cd $HOME\1151-py-final-project
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
python app.py
```

### 更新

伺服器如果還開著，先按 `Ctrl + C` 關掉，然後依序輸入：

```powershell
cd $HOME\1151-py-final-project
```

```powershell
git pull
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt --upgrade
```

```powershell
python app.py
```

瀏覽器按 `Ctrl + Shift + R` 強制重新整理。存好的方案在 `data\plans\`，`git pull` 不會動到它們。

### Windows 常見問題

| 狀況 | 怎麼辦 |
| --- | --- |
| `py` 或 `python` 找不到 | 安裝完沒有重開 PowerShell；或安裝時沒勾 Add python.exe to PATH，重新執行安裝檔選「Modify」把它勾起來 |
| 打 `python` 卻跳出 Microsoft Store | 這是 Windows 內建的假捷徑。用 `py` 代替，或到「設定 → 應用程式 → 進階應用程式設定 → 應用程式執行別名」把兩個 python 關掉 |
| `Activate.ps1` 出現「已停用指令碼執行」 | 執行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 後再啟用一次 |
| `git` 找不到 | 裝完 Git 要重開 PowerShell |
| `pip install` 裝到系統的 Python | 虛擬環境沒啟用，先執行 `.venv\Scripts\Activate.ps1`，確認提示字元有 `(.venv)` |
| Windows 防火牆跳出視窗 | 選「取消」或只允許私人網路都可以，自己電腦的瀏覽器開 localhost 不受影響 |

## 遇到問題

| 狀況 | 怎麼辦 |
| --- | --- |
| `python3 -m venv .venv` 出現 `ensurepip is not available` | 少了 venv 套件，執行 `sudo apt install -y python3-venv`，再建一次 |
| `pip install` 出現 `externally-managed-environment` | 虛擬環境沒啟用，先執行 `source .venv/bin/activate`，確認提示字元有 `(.venv)` |
| `python: command not found` | 虛擬環境沒啟用；沒有虛擬環境時要打 `python3` |
| `Address already in use`（5000 埠被占用） | 換一個埠：`PORT=5001 python app.py`，瀏覽器改開 <http://localhost:5001> |
| 伺服器有跑，Windows 瀏覽器卻打不開 localhost | 改用 `HOST=0.0.0.0 python app.py` 啟動，在 Ubuntu 輸入 `hostname -I` 查 WSL 的 IP，瀏覽器開 `http://那個IP:5000`。這個模式會自動關掉 debug |
| 網頁顯示「讀不到課綱系統」 | 在 Ubuntu 輸入 `curl -I https://mypu.pu.edu.tw` 看網路通不通；學校網站偶爾會暫時沒回應，等一下再重新整理 |

## GitHub Pages 展示版

不用安裝，打開網址就能用：**<https://kurihararyder.github.io/1151-py-final-project/>**

GitHub Pages 只能放檔案、不能跑 Python，瀏覽器也不能直接連學校網站，所以展示版是「先爬好再放上去」：GitHub Actions 每天台灣時間 06:23 和 18:23 自動執行 `build_static.py`，把整學期的課程和修課人數存成 JSON 發布出去，網頁再從 JSON 查詢。

| | 本機版（`python app.py`） | GitHub Pages 展示版 |
| --- | --- | --- |
| 課程資料 | 即時向課綱系統查 | 最新兩個學期的快照，每天更新兩次 |
| 修課人數 | 即時查詢 | 快照，網頁上方會寫資料時間 |
| 查詢條件 | 全部 | 全部，結果和課綱系統一樣 |
| 存檔 | `data/plans/` 資料夾 | 這台電腦的瀏覽器裡（換電腦就沒有） |
| 要安裝 | Python、Git | 不用 |

### 第一次設定（只要做一次）

1. 到 GitHub 專案頁面，點上方的 **Settings**，左邊選 **Pages**。
2. **Build and deployment** 底下的 **Source** 選 **GitHub Actions**。
3. 點上方的 **Actions**，左邊選 **GitHub Pages**，右邊按 **Run workflow** → **Run workflow**。
4. 等它跑完（大約 20 分鐘：開課班級有八百多個要查，這部分 20 小時內沿用，所以同一天的第二次會快一些），兩個步驟都打勾就好了，網址會顯示在 deploy 那一格。

### 上台前想要最新的人數

到 **Actions** → **GitHub Pages** → **Run workflow** 手動跑一次，跑完後網頁按 `Ctrl + Shift + R` 重新整理。

### 在自己電腦預覽展示版

```bash
python build_static.py
```

```bash
python -m http.server 8000 -d site
```

瀏覽器開 <http://localhost:8000>。`build_static.py` 的選項可以用 `python build_static.py --help` 查，例如 `--semesters 1152` 只做一個學期、`--no-seats` 不抓人數。

## 其他指令

以下都在 Ubuntu 終端機、專案資料夾裡執行，而且要先啟用虛擬環境（`source .venv/bin/activate`）。

### 命令列爬蟲

不開網頁也能抓：

```bash
python crawl.py courses 1151              # 整學期課程，存成 data/courses_1151.json 和 .csv
python crawl.py courses 1151 --unit 72    # 只抓資工系
python crawl.py seats 0793 0800           # 查即時修課人數
```

### 測試

```bash
python -m pytest
```

測試只用寫死的範例資料，不會連學校網站。

## 專案結構

```
app.py                  Flask 伺服器與 API
crawl.py                命令列爬蟲
build_static.py         產生 GitHub Pages 展示版（site/）
pu_course/
  catalog.py            課綱查詢系統爬蟲（CSRF token、查詢、下拉選單）
  seats.py              即時修課人數爬蟲
  timeslot.py           解析「時間地點」字串、找衝堂
  plans.py              方案存檔
templates/index.html    網頁
static/css/             樣式（tokens.css 放顏色與字型）
static/img/campus.jpg   首頁上方的校園照片
static/js/app.js        前端互動
static/js/static-site.js 展示版用：讀 JSON 代替 API
.github/workflows/      自動發布到 GitHub Pages
tests/                  單元測試
data/plans/             存檔的方案
```

## 爬蟲怎麼做的

### 課綱查詢系統

這個網站是 jQuery 用 AJAX 跟後端要資料，所以直接模仿瀏覽器送同樣的請求：

1. `GET` 首頁，拿到 `PHPSESSID` 和 `ci_session` 兩個 cookie，順便用 BeautifulSoup 把下拉選單的選項（學期、星期、節次、大樓…）解析出來。
2. 每次查詢前 `GET getCsrfToken` 拿一次性的 `csrf_token`。同一個 token 用第二次會被擋（403）。
3. `POST fullSearch`，欄位名稱和網頁表單一樣（`fullYearsem`、`weekand`、`classHour`…），回傳 JSON。
4. 開課單位、開課班級分別用 `fetchOfferUnit`、`fetchOfferClass` 取得。

請求要帶 `X-Requested-With: XMLHttpRequest` 和 `Referer`，少了會回 403。合授課程同一個選課代號每位老師各一列，程式會合併成一筆。

「時間地點」是一串文字，例如 `五  3：靜安127; 4：一研101`、`二  3、 4：伯鐸313<br>四  6：伯鐸313`，`timeslot.py` 把它拆成（星期, 節次, 教室），課表和衝堂判斷都靠它。

### 即時修課人數

`q_person.php` 是傳統表單，`POST selectno=選課代號` 後回傳一張表格，表格的列會隨選課階段改變：

| 階段 | 表格內容 | 程式裡的 `kind` |
| --- | --- | --- |
| 初選（一階）一般課程 | 人數上限、一階加選人數 | `registered` |
| 初選（一階）通識 | 人數上限、一階第 1～10 志願 | `wishes`（加總成登記人數） |
| 加退選 | 人數上限、修課人數 | `enrolled`（餘額＝上限減已選，最低 0；頁面上的「人數餘額」那列被學校註解掉了） |

查詢首頁那行紅字「目前查詢年度為 115下學期第一階段」會被解析成學期代碼 `1152`，前端只在查同一個學期時才去抓即時人數。同時查多門課時用 4 條執行緒，結果快取 60 秒，避免一直打學校伺服器。

## 注意

- 這是預排工具，正式選課還是要到學校的選課系統。
- 課程資料快取 10 分鐘、即時人數快取 1 分鐘。
- 課綱系統在初選期間不提供餘額（`showRemain` 是 false），所以名額欄的數字都是從修課人數查詢抓的；不是目前學期的課會顯示「無資料」。
- 電腦要能連上 `mypu.pu.edu.tw` 和 `alcat.pu.edu.tw`。打開網頁卻顯示「讀不到課綱系統」，通常是網路斷了或學校網站暫時沒回應，等一下再重新整理。
