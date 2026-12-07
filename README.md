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
- **即時餘額**：加入課表時自動到修課人數查詢抓該門課的上限與已選人數，也可以按「更新即時餘額」一次全部重抓。
- **篩選**：勾「不顯示會衝堂的課」或「只看還有餘額」。
- **存檔**：方案存成 `data/plans/方案名稱.json`，之後可以載入；也能匯出 CSV（Excel 開得了）或直接列印課表。目前的課表會自動記在瀏覽器裡，重新整理不會不見。
- **網址記住查詢條件**：查詢後網址會帶上條件，複製網址給同學就能看到同樣的結果。

## 執行

需要 Python 3.10 以上。

```bash
pip install -r requirements.txt
```

```bash
python app.py
```

打開瀏覽器到 <http://127.0.0.1:5000>。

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
