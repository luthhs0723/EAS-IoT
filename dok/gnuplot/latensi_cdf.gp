load "dok/gnuplot/umum.gp"
set output "dok/gbr/latensi_cdf.pdf"

set xlabel "Waktu inferensi (mikrodetik)"
set ylabel "Proporsi kumulatif"
set yrange [0:1.05]
set xrange [330:364]
set key bottom right reverse Left samplen 2 spacing 1.2 box lc rgb "#D0D0D0"

set arrow from 336,0 to 336,0.50 nohead ls 9
set arrow from 340,0 to 340,0.95 nohead ls 2
set label "Median = 336 us" at 342.5,0.42 font ",8.5"
set label "p95 = 340 us" at 342.5,0.88 font ",8.5"
set label "Maks = 362 us" at 352.5,0.96 font ",8.5"

plot "dok/dat/latensi_cdf.dat" using 1:($2/100.0) with steps ls 1 title "CDF empiris (n = 1000, 240 MHz)"