# PS1『beatmania』過去作 9 タイトル詳細解析レポート (`BMDATA.PAK` / `EXE` 曲テーブル)

## beatmania APPEND 3rdMIX (`3rdMIX.bin`, generation=`early`)
- `BMDATA.PAK`: total_sec=`9383` (18.33 MB), TOC `first_sec=126`, `count=179`, `last_used=9383` (**100.0%**)
- `pre_gap` sectors `1..125`: nonzero=0, samples=[]
- TOC内 大型エントリ (>=50KB): 55件
  - `[  1]` sec=  136 size=188,467B head=`33 B8 02 00 …`
  - `[  3]` sec=  230 size=198,344B head=`C8 E6 02 00 …`
  - `[ 10]` sec=  350 size=375,440B head=`00 00 08 30 …`
  - `[ 11]` sec=  534 size=168,740B head=`24 6B 02 00 …`
  - `[ 16]` sec=  623 size=454,432B head=`00 00 08 00 …`
  - `[ 17]` sec=  845 size=221,306B head=`7A 40 03 00 …`
  - `[ 23]` sec=  968 size=479,648B head=`00 00 08 30 …`
  - `[ 24]` sec= 1203 size=213,059B head=`43 18 03 00 …`
- EXE `SLPM_861.84` (`t_addr=0x80010000`, `t_size=0x30000`): str_clusters=1, stream_tables=0
  - Cluster off=`0x02F084` (RAM `0x8003E884`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']
- EXE `APPEND.EXE` (`t_addr=0x80180000`, `t_size=0x36000`): str_clusters=0, stream_tables=0

## beatmania APPEND 4thMIX ~the beat goes on~ (`4thMIX.bin`, generation=`mid`)
- `BMDATA.PAK`: total_sec=`18755` (36.63 MB), TOC `first_sec=1`, `count=57`, `last_used=2058` (**11.0%**)
- **未カバー後半領域 (`2058..18755`, 16697 secs)**: nonzero_secs=8722, `00 00 08 30`=29件, `80 80 80 80`=0件, sub_tocs=[(10000, 1, 236, 1, 2548)]
  - `last_used` 先頭64B: `00 00 00 00 …`
- TOC内 大型エントリ (>=50KB): 15件
  - `[  1]` sec=   11 size=121,905B head=`31 B4 01 00 …`
  - `[  6]` sec=   77 size=204,192B head=`00 00 08 30 …`
  - `[  7]` sec=  177 size=139,289B head=`19 00 02 00 …`
  - `[ 13]` sec=  257 size=419,584B head=`00 00 08 00 …`
  - `[ 14]` sec=  462 size=151,445B head=`95 27 02 00 …`
  - `[ 20]` sec=  547 size=269,344B head=`00 00 08 30 …`
  - `[ 21]` sec=  679 size=153,918B head=`3E 31 02 00 …`
  - `[ 26]` sec=  764 size=244,352B head=`00 00 08 00 …`
- EXE `SLPM_862.66` (`t_addr=0x80010000`, `t_size=0x31800`): str_clusters=1, stream_tables=0
  - Cluster off=`0x02FFCC` (RAM `0x8003F7CC`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']
- EXE `APPEND.EXE` (`t_addr=0x80180000`, `t_size=0x3B800`): str_clusters=1, stream_tables=0
  - Cluster off=`0x03A8F4` (RAM `0x801BA0F4`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']

## beatmania APPEND 5thMIX ~Time to get down~ (`5thMIX.bin`, generation=`mid`)
- `BMDATA.PAK`: total_sec=`25124` (49.07 MB), TOC `first_sec=1`, `count=45`, `last_used=2089` (**8.3%**)
- **未カバー後半領域 (`2089..25124`, 23035 secs)**: nonzero_secs=15067, `00 00 08 30`=50件, `80 80 80 80`=25件, sub_tocs=[(10000, 2, 400, 2, 85096)]
  - `last_used` 先頭64B: `00 00 00 00 …`
- TOC内 大型エントリ (>=50KB): 14件
  - `[  1]` sec=   11 size=121,542B head=`C6 B2 01 00 …`
  - `[  6]` sec=   76 size=204,192B head=`00 00 08 30 …`
  - `[  7]` sec=  176 size=228,712B head=`68 4D 03 00 …`
  - `[ 13]` sec=  304 size=470,320B head=`00 00 08 30 …`
  - `[ 14]` sec=  534 size=222,075B head=`7B 3B 03 00 …`
  - `[ 15]` sec=  643 size= 58,900B head=`01 00 06 00 …`
  - `[ 21]` sec=  694 size=475,552B head=`00 00 08 30 …`
  - `[ 22]` sec=  927 size=287,435B head=`CB 3A 04 00 …`
- EXE `SLPM_863.22` (`t_addr=0x80010000`, `t_size=0x31800`): str_clusters=1, stream_tables=0
  - Cluster off=`0x02FFCC` (RAM `0x8003F7CC`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']
- EXE `APPEND.EXE` (`t_addr=0x80180000`, `t_size=0x3E000`): str_clusters=1, stream_tables=0
  - Cluster off=`0x03D220` (RAM `0x801BCA20`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']

## beatmania (ARCADE 2ndMIX) (`beatmania.bin`, generation=`early`)
- `BMDATA.PAK`: total_sec=`11722` (22.89 MB), TOC `first_sec=222`, `count=238`, `last_used=11722` (**100.0%**)
- `pre_gap` sectors `1..221`: nonzero=0, samples=[]
- TOC内 大型エントリ (>=50KB): 69件
  - `[  1]` sec=  232 size=188,467B head=`33 B8 02 00 …`
  - `[  8]` sec=  348 size=446,816B head=`00 00 08 00 …`
  - `[  9]` sec=  567 size=469,440B head=`00 00 08 00 …`
  - `[ 10]` sec=  797 size=196,222B head=`7E CE 02 00 …`
  - `[ 15]` sec=  899 size=454,432B head=`00 00 08 00 …`
  - `[ 16]` sec= 1121 size=224,471B head=`D7 44 03 00 …`
  - `[ 23]` sec= 1255 size=475,696B head=`00 00 08 00 …`
  - `[ 24]` sec= 1488 size=192,157B head=`9D C6 02 00 …`
- EXE `SLPM_861.26` (`t_addr=0x80010000`, `t_size=0x7C000`): str_clusters=5, stream_tables=0
  - Cluster off=`0x0630FC` (RAM `0x800728FC`) stride=4B count=14 samples=['OK          ', 'CARD ON     ', 'CARD OFF    ', 'COM ERR     ', 'CARD ERR    ', 'FOPEN ERR   ']
  - Cluster off=`0x0644C8` (RAM `0x80073CC8`) stride=4B count=18 samples=['CARD CHECKING...', 'NO FORMAT CARD', 'FORMAT?', 'FORMAT FAILED', 'FORMAT FAILED', 'NOW FORMATTING...']
  - Cluster off=`0x06452C` (RAM `0x80073D2C`) stride=4B count=8 samples=['NORMAL', 'ORIGINAL', 'NO ARCADE REPLAY DATA', 'NO APPEND REPLAY DATA', 'CARD CHECK FAILED', 'DATA SAVE FAILED']
  - Cluster off=`0x066CF4` (RAM `0x800764F4`) stride=4B count=73 samples=['FuncEnd,', 'FuncNone,', 'FuncJump,', 'FuncLoop,', 'FuncInfinity,', 'FuncNULL,']
  - Cluster off=`0x06909C` (RAM `0x8007889C`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']

## beatmania APPEND ClubMIX (`ClubMIX2.BIN`, generation=`mid`)
- `BMDATA.PAK`: total_sec=`24199` (47.26 MB), TOC `first_sec=1`, `count=79`, `last_used=3480` (**14.4%**)
- **未カバー後半領域 (`3480..24199`, 20719 secs)**: nonzero_secs=14143, `00 00 08 30`=46件, `80 80 80 80`=47件, sub_tocs=[(10000, 2, 354, 2, 33070)]
  - `last_used` 先頭64B: `00 00 00 00 …`
- TOC内 大型エントリ (>=50KB): 26件
  - `[  6]` sec=   26 size=156,832B head=`00 00 08 30 …`
  - `[ 10]` sec=  109 size=402,592B head=`00 00 08 00 …`
  - `[ 11]` sec=  306 size=112,371B head=`F3 96 01 00 …`
  - `[ 17]` sec=  372 size=419,584B head=`00 00 08 00 …`
  - `[ 18]` sec=  577 size=103,898B head=`DA 75 01 00 …`
  - `[ 23]` sec=  638 size=427,792B head=`00 00 08 30 …`
  - `[ 24]` sec=  847 size=136,593B head=`91 F5 01 00 …`
  - `[ 29]` sec=  922 size=465,200B head=`00 00 08 30 …`
- EXE `SLPM_866.92` (`t_addr=0x80010000`, `t_size=0x31800`): str_clusters=1, stream_tables=0
  - Cluster off=`0x02FFCC` (RAM `0x8003F7CC`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']
- EXE `APPEND.EXE` (`t_addr=0x80180000`, `t_size=0x3E000`): str_clusters=1, stream_tables=0
  - Cluster off=`0x03CF90` (RAM `0x801BC790`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']

## beatmania APPEND GOTTAMIX (`GOTTAMIX.BIN`, generation=`early`)
- `BMDATA.PAK`: total_sec=`7866` (15.36 MB), TOC `first_sec=103`, `count=162`, `last_used=7866` (**100.0%**)
- `pre_gap` sectors `1..102`: nonzero=0, samples=[]
- TOC内 大型エントリ (>=50KB): 51件
  - `[  1]` sec=  113 size=215,087B head=`2F 20 03 00 …`
  - `[  3]` sec=  223 size= 67,720B head=`01 00 08 00 …`
  - `[  8]` sec=  269 size=475,408B head=`00 00 08 30 …`
  - `[  9]` sec=  502 size=122,104B head=`F8 C4 01 00 …`
  - `[ 14]` sec=  569 size=463,728B head=`00 00 08 30 …`
  - `[ 15]` sec=  796 size=199,541B head=`75 EB 02 00 …`
  - `[ 22]` sec=  916 size=461,328B head=`00 00 08 30 …`
  - `[ 23]` sec= 1142 size=290,223B head=`AF 4D 04 00 …`
- EXE `SLPM_862.29` (`t_addr=0x80010000`, `t_size=0x30000`): str_clusters=1, stream_tables=0
  - Cluster off=`0x02F084` (RAM `0x8003E884`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']
- EXE `APPEND.EXE` (`t_addr=0x80180000`, `t_size=0x3E800`): str_clusters=1, stream_tables=0
  - Cluster off=`0x03D994` (RAM `0x801BD194`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']

## beatmania APPEND GOTTAMIX2 ~Going Global~ (`GOTTAMIX2.BIN`, generation=`mid`)
- `BMDATA.PAK`: total_sec=`22544` (44.03 MB), TOC `first_sec=1`, `count=82`, `last_used=3528` (**15.6%**)
- **未カバー後半領域 (`3528..22544`, 19016 secs)**: nonzero_secs=12504, `00 00 08 30`=39件, `80 80 80 80`=10件, sub_tocs=[(10000, 2, 269, 2, 79106)]
  - `last_used` 先頭64B: `00 00 00 00 …`
- TOC内 大型エントリ (>=50KB): 27件
  - `[  1]` sec=   11 size= 79,106B head=`02 15 01 00 …`
  - `[  6]` sec=   57 size= 58,688B head=`00 00 08 30 …`
  - `[ 10]` sec=   94 size=469,328B head=`00 00 08 00 …`
  - `[ 11]` sec=  324 size=158,035B head=`53 41 02 00 …`
  - `[ 16]` sec=  414 size=437,776B head=`00 00 08 00 …`
  - `[ 17]` sec=  628 size=108,138B head=`6A 7E 01 00 …`
  - `[ 22]` sec=  692 size=419,152B head=`00 00 08 00 …`
  - `[ 23]` sec=  897 size=103,702B head=`16 75 01 00 …`
- EXE `SLPM_865.74` (`t_addr=0x80010000`, `t_size=0x31800`): str_clusters=1, stream_tables=0
  - Cluster off=`0x02FFCC` (RAM `0x8003F7CC`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']
- EXE `APPEND.EXE` (`t_addr=0x80180000`, `t_size=0x3E000`): str_clusters=1, stream_tables=0
  - Cluster off=`0x03CF90` (RAM `0x801BC790`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']

## beatmania THE SOUND OF TOKYO (`THE SOUND OF TOKYO.BIN`, generation=`mid`)
- `BMDATA.PAK`: total_sec=`4734` (9.25 MB), TOC `first_sec=1`, `count=158`, `last_used=4734` (**100.0%**)
- TOC内 大型エントリ (>=50KB): 28件
  - `[  5]` sec=   10 size=213,856B head=`00 00 08 30 …`
  - `[ 16]` sec=  176 size=471,024B head=`00 00 08 30 …`
  - `[ 28]` sec=  475 size=471,520B head=`00 00 08 30 …`
  - `[ 39]` sec=  770 size=468,400B head=`00 00 08 30 …`
  - `[ 50]` sec= 1051 size=460,512B head=`00 00 08 30 …`
  - `[ 51]` sec= 1276 size= 90,478B head=`6E 41 01 00 …`
  - `[ 61]` sec= 1353 size=470,928B head=`00 00 08 30 …`
  - `[ 62]` sec= 1583 size=292,346B head=`FA 55 04 00 …`
- EXE `SLPM_867.69` (`t_addr=0x80010000`, `t_size=0xA0800`): str_clusters=4, stream_tables=0
  - Cluster off=`0x054594` (RAM `0x80063D94`) stride=4B count=14 samples=['OK          ', 'CARD ON     ', 'CARD OFF    ', 'COM ERR     ', 'CARD ERR    ', 'FOPEN ERR   ']
  - Cluster off=`0x055164` (RAM `0x80064964`) stride=4B count=18 samples=['CARD CHECKING...', 'NO FORMAT CARD', 'FORMAT?', 'FORMAT FAILED', 'FORMAT FAILED', 'NOW FORMATTING...']
  - Cluster off=`0x0551C8` (RAM `0x800649C8`) stride=4B count=8 samples=['NORMAL', 'ORIGINAL', 'NO REPLAY DATA', 'NO APPEND REPLAY DATA', 'CARD CHECK FAILED', 'DATA SAVE FAILED']
  - Cluster off=`0x05920C` (RAM `0x80068A0C`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']

## beatmania APPEND Yebisu MIX (`YabiusMIX.bin`, generation=`early`)
- `BMDATA.PAK`: total_sec=`4042` (7.89 MB), TOC `first_sec=24`, `count=77`, `last_used=4042` (**100.0%**)
- `pre_gap` sectors `1..23`: nonzero=0, samples=[]
- TOC内 大型エントリ (>=50KB): 24件
  - `[  1]` sec=   34 size=265,932B head=`CC E6 03 00 …`
  - `[  6]` sec=  172 size=470,656B head=`00 00 08 00 …`
  - `[  7]` sec=  402 size=253,417B head=`E9 AD 03 00 …`
  - `[ 13]` sec=  536 size=437,776B head=`00 00 08 00 …`
  - `[ 14]` sec=  750 size=472,176B head=`00 00 08 00 …`
  - `[ 15]` sec=  981 size=188,291B head=`83 B7 02 00 …`
  - `[ 21]` sec= 1102 size=476,448B head=`00 00 08 00 …`
  - `[ 22]` sec= 1335 size=165,630B head=`FE 56 02 00 …`
- EXE `SLPM_861.27` (`t_addr=0x80010000`, `t_size=0x30000`): str_clusters=1, stream_tables=0
  - Cluster off=`0x02F084` (RAM `0x8003E884`) stride=4B count=15 samples=['CdlSync', 'CdlNop', 'CdlSetloc', 'CdlPlay', 'CdlForward', 'CdlBackward']
