# IBEX inbox

ibex.bg (Independent Bulgarian Energy Exchange) blocks automatic downloads and shows only the
last three months, so its day-ahead prices are dropped here by hand once a month.

1. Early each month, on ibex.bg open the day-ahead market historical data, choose the whole
   previous month (or any longer span within the last three months), "Prices and Volumes", and
   export the CSV.
2. On github.com, open this folder (inbox/ibex), click "Add file" > "Upload files", drop the
   file and click "Commit changes". Any file name works. Files may overlap; newer ones win.
3. The site update starts on its own. It averages each day, publishes the figures on
   /electricity-prices/, keeps the file as data/ibex/files/IBEX_DAM_<first>_to_<last>_<id>.csv
   and empties this folder. If the file stays here, it could not be read: the pipeline alert
   issue says why.

A month is shown from IBEX once every day of it is here. Months before our first file, and
neighboring countries, come from Ember's monthly averages of ENTSO-E data (automatic).
