# 靜宜預排課

115-1 Python 期末專題。用爬蟲即時抓靜宜大學的課程與修課人數，在網頁上排出一週課表，衝堂直接標出來，排好的課表可以存檔。

資料來源：

- 課程：[靜宜大學課綱查詢系統](https://mypu.pu.edu.tw/Framework/Academic/CourseCatalogSys/)
- 即時餘額：[即時修課人數查詢](https://alcat.pu.edu.tw/choice/q_person.php)

![左邊查課，右邊課表；滑鼠停在 2246 上，課表用紅色虛線框提醒它會和 2245 衝堂](docs/screenshot.png)

![查詢條件，欄位和課綱查詢系統相同](docs/filters.png)

## 功能

- **查詢條件和課綱系統一樣**：學期別、選課代號、星期、節次、大樓、修別、課程名稱、授課教師、開課單位、開課班級（選了開課單位才會出現）、課程種類、語言。也可以只打課程或老師名稱快速查。
- **滑過就預覽**：滑鼠移到查詢結果的某一列，右邊課表會用虛線框出那門課的位置；會衝堂的話，框會變成紅色並寫出跟哪門課衝。
- **一週課表**：必修紅、選修藍、通識綠。同一天連續的節次合成一塊，衝堂的課並排顯示，上方統計課程數、學分、衝堂節數。
- **節次時間**：課表左邊每一節都標上開始時間，滑到課程方塊上會顯示完整上課時段；查詢條件的「節次」選單也附上時間。對照表在 `pu_course/timeslot.py` 的 `PERIOD_TIMES`，第 2～10 節是用選課系統匯出的課表核對過的，第 1 節、中午、第 11～13 節還沒確認，暫時只顯示節次。
- **即時餘額**：加入課表時自動到修課人數查詢抓該門課的上限與已選人數，也可以按「更新即時餘額」一次全部重抓。
- **篩選**：勾「不顯示會衝堂的課」或「只看還有餘額」。
- **存檔**：方案存成 `data/plans/方案名稱.json`，之後可以載入；也能匯出 CSV（Excel 開得了）或直接列印課表。目前的課表會自動記在瀏覽器裡，重新整理不會不見。
- **網址記住查詢條件**：查詢後網址會帶上條件，複製網址給同學就能看到同樣的結果。

## 安裝

### 1. 先準備好

| 需要 | 版本 | 下載 |
| --- | --- | --- |
| Python | 3.10 以上 | <https://www.python.org/downloads/> |
| Git | 任何版本 | <https://git-scm.com/downloads>（不想裝 Git 也可以，見下面「下載 ZIP」） |

Windows 安裝 Python 時，第一個畫面要勾 **Add python.exe to PATH**，不然終端機會找不到 `python`。

裝好後打開終端機確認版本（Windows 用「PowerShell」，macOS 用「終端機」）：

```bash
python --version
```

```bash
git --version
```

macOS 如果顯示 `command not found: python`，後面的指令把 `python` 換成 `python3`、`pip` 換成 `pip3`。

### 2. 下載專案

```bash
git clone https://github.com/Kurihararyder/1151-py-final-project.git
```

```bash
cd 1151-py-final-project
```

**下載 ZIP**：沒有 Git 的話，到 GitHub 專案頁按綠色的 **Code** → **Download ZIP**，解壓縮後在終端機用 `cd` 進到那個資料夾。之後要更新就得重新下載一次 ZIP。

### 3. 建立虛擬環境

虛擬環境會把這個專案用的套件裝在專案資料夾裡的 `.venv`，不會影響電腦上其他 Python 程式。

**Windows（PowerShell）**

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

如果出現「因為這個系統上已停用指令碼執行」，先執行下面這行，再重新啟用一次：

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

**macOS / Linux**

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

啟用成功後，終端機每一行最前面會出現 `(.venv)`。之後每次打開新的終端機，都要先 `cd` 到專案資料夾再啟用一次。

### 4. 安裝套件

```bash
pip install -r requirements.txt
```

會裝 Flask、requests、BeautifulSoup、lxml 和 pytest。

### 5. 啟動

```bash
python app.py
```

看到 `Running on http://127.0.0.1:5000` 後，用瀏覽器打開 <http://127.0.0.1:5000>。要關掉伺服器，在終端機按 `Ctrl + C`。

**5000 埠被占用**（macOS 常見，因為 AirPlay 接收器用了 5000）：換一個埠啟動，然後打開 <http://127.0.0.1:5001>。

macOS / Linux：

```bash
PORT=5001 python app.py
```

Windows（PowerShell）：

```powershell
$env:PORT=5001; python app.py
```

## 更新

專案有新版本時，在專案資料夾裡依序執行：

```bash
git pull
```

先啟用虛擬環境（Windows 是 `.venv\Scripts\Activate.ps1`，macOS / Linux 是 `source .venv/bin/activate`），再更新套件：

```bash
pip install -r requirements.txt --upgrade
```

最後重新啟動伺服器：如果它還開著，先按 `Ctrl + C` 關掉，再執行 `python app.py`。瀏覽器按 `Ctrl + Shift + R`（macOS 是 `Cmd + Shift + R`）強制重新整理，才會載入新的樣式。

存好的方案在 `data/plans/`，`git pull` 不會動到它們。

如果 `git pull` 說本機有修改、無法合併，可以先把你的修改暫存起來再更新（之後用 `git stash pop` 拿回來）：

```bash
git stash
```

```bash
git pull
```

## 其他指令

以下都要先啟用虛擬環境。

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
pu_course/
  catalog.py            課綱查詢系統爬蟲（CSRF token、查詢、下拉選單）
  seats.py              即時修課人數爬蟲
  timeslot.py           解析「時間地點」字串、找衝堂
  plans.py              方案存檔
templates/index.html    網頁
static/css/             樣式（tokens.css 放顏色與字型）
static/img/campus.jpg   首頁上方的校園照片
static/js/app.js        前端互動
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

`q_person.php` 是傳統表單，`POST selectno=選課代號` 後回傳一張表格，解析「人數上限」「修課人數」兩格。頁面上的「人數餘額」那列被學校註解掉了，所以餘額是自己算的（上限減已選，最低 0）。同時查多門課時用 4 條執行緒，結果快取 60 秒，避免一直打學校伺服器。

## 注意

- 這是預排工具，正式選課還是要到學校的選課系統。
- 課程資料快取 10 分鐘、餘額快取 1 分鐘。
- 舊學期的課綱系統不提供餘額，表格會顯示「無資料」。
- 電腦要能連上 `mypu.pu.edu.tw` 和 `alcat.pu.edu.tw`。打開網頁卻顯示「讀不到課綱系統」，通常是網路斷了或學校網站暫時沒回應，等一下再重新整理。
