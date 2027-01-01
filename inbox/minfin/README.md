# Ministry of Finance inbox

minfin.bg blocks automatic downloads, so its monthly budget bulletin is dropped here by hand.

1. On minfin.bg, open Статистика > Месечен бюлетин за изпълнението на бюджета and download the
   newest month's PDF ("Информационен бюлетин. Изпълнение на държавния бюджет и основните
   показатели по консолидираната фискална програма").
   Also, from Статистика > Консолидирана фискална програма > "Данни по консолидираната фискална
   програма (месечни)", download the newest month's .xls file (named like 2026-EU funds_1026_BG_WEB.xls).
   It comes out the same day as the bulletin and splits spending by kind.
   And from Статистика > Месечен бюлетин "Дълг и гаранции на подсектор „Централно управление“",
   the newest month's PDF (monthly government debt). It comes out a few days earlier
   (October 2026: November 27).
2. On github.com, open this folder (inbox/minfin), click "Add file" > "Upload files", drop the
   files and click "Commit changes". Any file name works.
   Only these three are needed. The state budget table, the fiscal reserve table and the cash flow
   forecast from the same pages are put away in data/minfin/extra/ if they are uploaded.
3. The site update starts on its own. It reads the figures, publishes them on
   /government-debt-and-budget/, keeps the PDF as data/minfin/bulletins/BULETIN_<year>-<month>.pdf
   and empties this folder. If the file stays here, it could not be read: the pipeline alert
   issue says why.

The bulletin for a month usually appears in the last working days of the following month
(October 2026 was published on November 30, 2026).
